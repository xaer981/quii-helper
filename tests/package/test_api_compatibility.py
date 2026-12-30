"""Offline backward compatibility checks against a reviewed release wheel."""

import inspect
import json
from dataclasses import MISSING, dataclass, field, fields, is_dataclass
from pathlib import Path, PurePath
from typing import Literal, get_type_hints, is_typeddict

import pytest

from tests.package.public_api import public_objects, root_exports

BASELINE = Path(__file__).with_name("compat") / "0.10.0"
P = inspect.Parameter


def _parameters(obj, *, bound=False):
    """Keep positional indexes, not the order of keyword-only parameters."""
    params = list(inspect.signature(obj).parameters.values())
    factories = {}
    if is_dataclass(obj):
        factories = {
            f.name: f.default_factory
            for f in fields(obj)
            if f.default_factory is not MISSING
        }
    for index, param in enumerate(params[1:] if bound else params):
        name = param.name
        if param.kind == P.POSITIONAL_ONLY:
            name = f"{index}/"
        elif param.kind == P.POSITIONAL_OR_KEYWORD:
            name = f"{index}:{name}"
        elif param.kind == P.VAR_POSITIONAL:
            name = "*" + name
        elif param.kind == P.VAR_KEYWORD:
            name = "**" + name
        if param.name in factories:
            name += f"={factories[param.name].__qualname__}()"
        elif isinstance(param.default, PurePath):
            name += f"=Path({param.default.as_posix()!r})"
        elif param.default is not P.empty:
            name += f"={param.default!r}"
        yield name


def _contract(name, obj, objects):
    if is_typeddict(obj):
        return {
            "kind": "TypedDict",
            "required": sorted(obj.__required_keys__),
            "optional": sorted(obj.__optional_keys__),
        }
    if inspect.isclass(obj):
        if issubclass(obj, Exception):
            return {
                "kind": "exception",
                "bases": [c.__name__ for c in obj.__mro__[1:-1]],
                "params": list(_parameters(obj.__init__, bound=True)),
            }
        result = {"kind": "class", "params": list(_parameters(obj))}
        if is_dataclass(obj):
            result["fields"] = [
                f.name for f in fields(obj) if not f.name.startswith("_")
            ]
        return result
    if "." not in name:
        return {"kind": "function", "params": list(_parameters(obj))}
    owner, member = name.split(".", 1)
    descriptor = inspect.getattr_static(objects[owner], member)
    if isinstance(descriptor, property):
        return {"kind": "property"}
    kind = "method"
    if isinstance(descriptor, (staticmethod, classmethod)):
        kind = type(descriptor).__name__
    return {
        "kind": kind,
        "params": list(_parameters(obj, bound=kind != "staticmethod")),
    }


def python_contract():
    """Capture names and call shapes, not implementation paths or doc text."""
    objects = public_objects(root_exports())
    return {
        name: _contract(name, obj, objects)
        for name, obj in sorted(objects.items())
        if name != "Camera.__init__"  # Covered by the class signature.
    }


def _incompatibilities(previous, current):
    for name, old in previous.items():
        new = current.get(name)
        if new is None:
            yield f"{name}: removed"
            continue
        if old["kind"] != new["kind"]:
            yield f"{name}: {old['kind']} changed to {new['kind']}"
            continue
        for key in ("params", "fields", "bases", "required", "optional"):
            for item in old.get(key, ()):
                if item not in new.get(key, ()):
                    yield f"{name}: missing or changed {key} entry {item}"
        for param in new.get("params", ()):
            if (
                param not in old["params"]
                and "=" not in param
                and not param.startswith("*")
            ):
                yield f"{name}: new required argument {param}"
        for key in new.get("required", ()):
            if key not in old["required"]:
                yield f"{name}: new required key {key}"


def test_released_python_api_is_compatible():
    previous = json.loads((BASELINE / "python.json").read_text("utf-8"))
    problems = list(_incompatibilities(previous, python_contract()))
    assert not problems, "\n".join(problems)


def test_rtsp_stats_preserve_nested_keys_and_value_types():
    objects = public_objects(root_exports())
    stats = objects["CameraRtspStreamStats"]
    source = objects["RtspSourceStats"]
    lifetime = objects["RtspLifetimeStats"]
    video = objects["RtspVideoStats"]
    audio = objects["RtspAudioStats"]
    assert {"source", "lifetime"} <= stats.__optional_keys__
    assert get_type_hints(stats)["source"] == source | None
    assert get_type_hints(stats)["lifetime"] is lifetime

    timing = {
        "frames": int,
        "first_frame_seconds": float | None,
        "last_frame_seconds": float | None,
        "last_frame_age_seconds": float | None,
        "gaps": int,
        "max_gap_seconds": float | None,
    }
    expected = {
        source: {"duration_seconds": float, "video": video, "audio": audio},
        lifetime: {
            "duration_seconds": float,
            "video_frames": int,
            "audio_frames": int,
            "reconnect_attempts": int,
            "reconnects": int,
        },
        video: {
            **timing,
            "codec": str | None,
            "width": int | None,
            "height": int | None,
            "sample_aspect_ratio": str | None,
            "display_aspect_ratio": str | None,
            "display_width": int | None,
            "display_height": int | None,
            "declared_fps": float | None,
            "measured_fps": float,
            "stream_fps": float | None,
        },
        audio: {
            **timing,
            "status": Literal[
                "not_observed", "supported", "unsupported", "invalid", "mixed"
            ],
            "codec": str | None,
            "sample_rate": int | None,
            "raw_channels": int | None,
            "effective_channels": int | None,
            "format_changed": bool,
        },
    }
    contract = python_contract()
    for model, fields in expected.items():
        assert contract[model.__name__]["required"] == sorted(fields)
        assert fields.items() <= get_type_hints(model).items()


def _sample(method):
    class Sample:
        run = method
        alias = method

    objects = public_objects([("Sample", Sample)])
    return {
        name: _contract(name, obj, objects) for name, obj in objects.items()
    }


@pytest.mark.parametrize(
    "changed",
    [
        lambda self, renamed, *, limit=5: None,
        lambda self, path, *, limit=10: None,
        lambda self, path, *, limit=5, required: None,
        lambda self, *, path, limit=5: None,
        lambda self, first=None, path=None, *, limit=5: None,
        property(lambda self: None),
        staticmethod(lambda path, *, limit=5: None),
    ],
)
def test_incompatible_member_changes_are_reported_for_both_names(changed):
    old = _sample(lambda self, path, *, limit=5: None)
    problems = list(_incompatibilities(old, _sample(changed)))
    assert {problem.split(":")[0] for problem in problems} == {
        "Sample.run",
        "Sample.alias",
    }


def test_optional_additions_and_keyword_reordering_are_compatible():
    old = _sample(lambda self, path, *, limit=5, audio=False: None)
    new = _sample(
        lambda self, path, mode=None, *, audio=False, limit=5, extra=0: None
    )
    assert not list(_incompatibilities(old, new))


def test_model_fields_and_default_factories_are_independent_contracts():
    @dataclass
    class Before:
        rows: list = field(default_factory=list)
        status: str = field(init=False, default="ready")

    @dataclass
    class After:
        rows: tuple = field(default_factory=tuple)

    old = {"Model": _contract("Model", Before, {})}
    new = {"Model": _contract("Model", After, {})}
    problems = list(_incompatibilities(old, new))
    assert any("status" in problem for problem in problems)
    assert any("rows=list()" in problem for problem in problems)


def test_removing_an_alias_is_not_hidden_by_the_original():
    old = _sample(lambda self: None)
    new = old.copy()
    del new["Sample.alias"]
    assert list(_incompatibilities(old, new)) == ["Sample.alias: removed"]


if __name__ == "__main__":
    # Print only: an ordinary test run must never refresh its own reference.
    rows = (
        json.dumps(k) + ": " + json.dumps(v)
        for k, v in python_contract().items()
    )
    print("{\n  " + ",\n  ".join(rows) + "\n}")
