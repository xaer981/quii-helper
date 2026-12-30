"""Discover the Python API shared by documentation and compatibility tests."""

import inspect
from typing import (
    Annotated,
    Literal,
    get_args,
    get_origin,
    get_type_hints,
    is_typeddict,
)

import quii_helper


def root_exports():
    return [(name, getattr(quii_helper, name)) for name in quii_helper.__all__]


def public_objects(exports):
    pending = list(exports)
    result = {}
    names = {obj: name for name, obj in pending if inspect.isclass(obj)}
    while pending:
        name, obj = pending.pop()
        if name in result or not (
            inspect.isclass(obj) or inspect.isfunction(obj)
        ):
            continue
        result[name] = obj
        if inspect.isclass(obj) and not is_typeddict(obj):
            members = {}
            for base in reversed(obj.__mro__):
                members.update(vars(base))
            for member_name, member in members.items():
                if member_name.startswith("_"):
                    continue
                if isinstance(member, (classmethod, staticmethod)):
                    member = member.__func__
                elif isinstance(member, property):
                    member = member.fget
                if inspect.isfunction(member):
                    pending.append((f"{name}.{member_name}", member))
            if name == "Camera":
                pending.append(("Camera.__init__", obj.__init__))
        else:
            try:
                hints = get_type_hints(obj)
                returns = (
                    list(hints.values())
                    if is_typeddict(obj)
                    else [hints.get("return")]
                )
            except Exception as exc:
                raise AssertionError(f"{name}: invalid annotations") from exc
            while returns:
                value = returns.pop()
                if get_origin(value) is Literal:
                    continue
                arguments = get_args(value)
                returns.extend(
                    arguments[:1]
                    if get_origin(value) is Annotated
                    else arguments
                )
                if inspect.isclass(value) and value.__module__.startswith(
                    "quii_helper."
                ):
                    pending.append(
                        (names.get(value, value.__qualname__), value)
                    )
    return result
