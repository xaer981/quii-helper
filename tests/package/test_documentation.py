"""Check public documentation without private settings or network calls."""

import ast
import inspect
import os
import re
import shlex
import unicodedata
import xml.etree.ElementTree as ET
from contextlib import nullcontext
from html.parser import HTMLParser
from io import StringIO
from pathlib import Path
from unittest.mock import Mock, call, patch
from urllib.parse import unquote, urlsplit

import black
import pytest
from dotenv import dotenv_values

from quii_helper import (
    AutonomousConfig,
    Camera,
    CameraDeviceRecordFileInfo,
    CameraDeviceRecordListInfo,
    CameraDeviceWifiListInfo,
    CameraStreamCredentials,
    ConfigurationError,
    QuiiConnectionError,
    cli,
    load_config,
)
from quii_helper.cloud.config.runtime import validate_runtime_config
from quii_helper.config.validation import (
    REQUIRED_CAMERA_APP_FIELDS,
    validate_camera_app_config,
)
from tests.package.public_api import public_objects, root_exports
from tests.package.test_bootstrap_cli import CLOUD_ENV

ROOT = Path(__file__).resolve().parents[2]
DOCUMENTS = sorted(
    [*ROOT.glob("*.md"), *(ROOT / "docs").glob("*.md")]
    + list((ROOT / ".github").rglob("*.md"))
)
PYTHON_BLOCK = re.compile(r"```python\s*\n(.*?)```", re.DOTALL)
ENV_BLOCK = re.compile(r"```dotenv\s*\n(.*?)```", re.DOTALL)
LINK = re.compile(r"(?<!!)\[[^\]\n]+\]\(([^)\s]+)\)")
METHOD_ROW = re.compile(
    r"^\| `([a-z_]+\([^`]*\))` \|.*? \| (.*)$", re.MULTILINE
)


class HtmlReferences(HTMLParser):
    """Collect HTML links, images and explicit compatibility anchors."""

    def __init__(self, text: str) -> None:
        super().__init__()
        self.urls: list[str] = []
        self.anchors: set[str] = set()
        self.feed(text)

    def handle_starttag(
        self, tag: str, attrs: list[tuple[str, str | None]]
    ) -> None:
        values = dict(attrs)
        anchor = values.get("id")
        if anchor:
            self.anchors.add(anchor)
        key = {"a": "href", "img": "src"}.get(tag)
        url = values.get(key) if key else None
        if url:
            self.urls.append(url)


def heading_ids(text: str) -> set[str]:
    """Match GitHub-style ids, including duplicate headings and Unicode marks."""
    text = re.sub(r"```.*?```", "", text, flags=re.DOTALL)
    result = HtmlReferences(text).anchors
    seen: dict[str, int] = {}
    for heading in re.findall(r"^#{1,6}\s+(.+?)\s*#*$", text, re.MULTILINE):
        heading = re.sub(r"<[^>]+>", "", heading).lower()
        slug = "".join(
            char
            for char in heading
            if char in "_ -" or unicodedata.category(char)[0] in "LNM"
        ).replace(" ", "-")
        count = seen.get(slug, 0)
        seen[slug] = count + 1
        result.add(f"{slug}-{count}" if count else slug)
    return result


def repository_target(source: Path, url: str) -> tuple[Path, str] | None:
    parsed = urlsplit(url)
    path = unquote(parsed.path)
    if not parsed.scheme:
        target = (source.parent / path).resolve() if path else source
    elif parsed.netloc == "raw.githubusercontent.com":
        prefix = "/xaer981/quii-helper/main/"
        if not path.startswith(prefix):
            return None
        target = ROOT / path[len(prefix) :]
    elif parsed.netloc == "github.com":
        root_url = "/xaer981/quii-helper"
        if path.rstrip("/") == root_url:
            target = ROOT / "README.md"
        else:
            prefixes = (f"{root_url}/blob/main/", f"{root_url}/tree/main/")
            prefix = next((p for p in prefixes if path.startswith(p)), None)
            if prefix is None:
                return None
            target = ROOT / path[len(prefix) :]
    else:
        return None
    return target, unquote(parsed.fragment)


def test_heading_ids_handle_code_duplicates_and_emoji() -> None:
    text = '# Quick Start \U0001f680\n## `Camera()`\n## `Camera()`\n<a id="legacy"></a>\n```\n# Hidden\n```'
    assert heading_ids(text) == {
        "quick-start-",
        "camera",
        "camera-1",
        "legacy",
    }


def test_html_references_decode_queries_and_collect_anchors() -> None:
    parsed = HtmlReferences(
        '<a id="old-section"></a><a href="https://example.com?a=1&amp;b=2">'
        '<img src="https://example.com/banner.svg" alt="Banner"></a>'
    )
    assert parsed.urls == [
        "https://example.com?a=1&b=2",
        "https://example.com/banner.svg",
    ]
    assert parsed.anchors == {"old-section"}


@pytest.mark.parametrize(
    "document", DOCUMENTS, ids=lambda p: str(p.relative_to(ROOT))
)
def test_repository_documentation_links(document: Path) -> None:
    text = document.read_text(encoding="utf-8")
    for url in [*LINK.findall(text), *HtmlReferences(text).urls]:
        resolved = repository_target(document, url)
        if resolved is None:
            continue
        target, fragment = resolved
        assert target.exists(), f"{document}: missing link target {url}"
        if fragment and target.suffix == ".md":
            assert fragment in heading_ids(
                target.read_text(encoding="utf-8")
            ), f"{document}: missing anchor {url}"


def test_issue_contact_links_target_existing_sections() -> None:
    source = ROOT / ".github/ISSUE_TEMPLATE/config.yml"
    for url in re.findall(
        r"^\s+url:\s+(\S+)", source.read_text(), re.MULTILINE
    ):
        resolved = repository_target(source, url)
        assert resolved is not None
        target, fragment = resolved
        assert target.exists()
        if fragment:
            assert fragment in heading_ids(target.read_text(encoding="utf-8"))


def test_readme_links_work_outside_a_checkout() -> None:
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    urls = [*LINK.findall(text), *HtmlReferences(text).urls]
    assert all(urlsplit(url).scheme == "https" for url in urls)


def test_readme_signal_banner_is_a_public_accessible_svg() -> None:
    url = "https://raw.githubusercontent.com/xaer981/quii-helper/main/docs/images/readme-signal.svg"
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    assert url in HtmlReferences(text).urls
    resolved = repository_target(ROOT / "README.md", url)
    assert resolved is not None
    path, _ = resolved
    root = ET.parse(path).getroot()
    namespace = "{http://www.w3.org/2000/svg}"
    assert root.tag == namespace + "svg"
    assert root.findtext(namespace + "title")
    assert root.findtext(namespace + "desc")
    assert root.get("viewBox") == "0 0 1080 338"
    assert all(
        node.tag not in {namespace + "script", namespace + "foreignObject"}
        for node in root.iter()
    )


def test_readme_preserves_existing_navigation_anchors() -> None:
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    assert {
        "features-",
        "compatibility-",
        "quick-start-",
        "rtsp-streaming-",
        "3-first-run-cloud-setup-and-key-save",
        "4-later-runs-lan-only-playback",
        "cloud-call-history",
        "local-archive-observations",
        "documentation-",
        "safety-and-limitations-",
        "support-the-project",
    } <= heading_ids(text)


@pytest.mark.parametrize(
    "original,guide,anchors",
    [
        (
            "setup",
            "app-settings",
            (
                "required-assets",
                "finding-apk-constants",
                "discovering-cloud-values",
            ),
        ),
        (
            "api",
            "archive-api",
            (
                "archive-queries",
                "local-archive-observations",
                "archive-downloads-and-metadata",
            ),
        ),
        (
            "api",
            "audio",
            (
                "receive-only-audio-experimental",
                "lan-talk-experimental",
                "computer-conversation-experimental",
            ),
        ),
    ],
)
def test_split_guides_preserve_incoming_links(original, guide, anchors):
    source = (ROOT / "docs" / f"{original}.md").read_text(encoding="utf-8")
    assert set(anchors) <= heading_ids(source)
    for anchor in anchors:
        assert f"({guide}.md#{anchor})" in source


def test_readme_quick_start_works_without_repository_examples() -> None:
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    quick_start = text.split("## Get Started", 1)[1].split(
        "## Choose The Source", 1
    )[0]
    assert "python -m pip install --upgrade quii-helper" in quick_start
    assert "quii-helper bootstrap --output data/stream_credentials.json" in (
        quick_start.split("<details>", 1)[0]
    )
    assert "quii-helper doctor --credentials data/stream_credentials.json" in (
        quick_start
    )
    assert "fetch_stream_credentials()" in quick_start
    assert "CameraStreamCredentials.load(" in quick_start
    assert quick_start.index(
        "quii-helper rtsp --credentials data/stream_credentials.json"
    ) < quick_start.index("CameraStreamCredentials.load(")
    assert "python -m examples." not in quick_start
    assert "git clone" not in quick_start
    operation_choice = quick_start.split("### 2 / Choose Your Scenario", 1)[
        1
    ].split('<a id="3-first-run', 1)[0]
    assert "docs/setup.md#cloud-call-history" in operation_choice
    assert "docs/setup.md#local-archive-observations" in operation_choice
    assert "docs/archive-cli.md" in operation_choice


@pytest.mark.parametrize(
    "document", [ROOT / "README.md", *(ROOT / "docs").glob("*.md")]
)
def test_current_guides_do_not_use_feature_release_markers(document: Path):
    text = document.read_text(encoding="utf-8")
    assert not re.search(
        r"\b(?:since|added in|released in) [*`v]*0\.\d+\.\d+"
        r"|\bquii-helper(?:\[[\w,-]+\])?>=0\.\d+\.\d+",
        text,
        re.IGNORECASE,
    )


@pytest.mark.parametrize("document", ["README.md", "docs/setup.md"])
def test_first_run_documents_all_required_cloud_settings(
    document: str, tmp_path: Path
) -> None:
    text = (ROOT / document).read_text(encoding="utf-8")
    block = next(
        block for block in ENV_BLOCK.findall(text) if "CLOUD_ACCOUNT=" in block
    )
    values = dotenv_values(stream=StringIO(block), interpolate=False)
    required = set(REQUIRED_CAMERA_APP_FIELDS.values()) | {
        "CLOUD_ACCOUNT",
        "CLOUD_PASSWORD",
        "DEVICE_ID",
    }
    assert set(values) == required
    assert all(values.values())
    assert text.index(block) < text.index(
        "cloud_camera.fetch_stream_credentials()"
    )
    numeric = {"CAMERA_APP_ID", "CAMERA_CLIENT_TYPE", "IP_REGION_ID"}
    config = load_config(
        project_root=tmp_path,
        env={
            name: (
                value
                if name.endswith("_URL")
                else "1" if name in numeric else "synthetic-value"
            )
            for name, value in values.items()
        },
    )
    validate_runtime_config(config)
    validate_camera_app_config(config)


@pytest.mark.parametrize("document", ["README.md", "docs/setup.md"])
def test_bootstrap_cli_is_explicit_and_follows_required_settings(document):
    text = (ROOT / document).read_text(encoding="utf-8")
    command = "quii-helper bootstrap --output data/stream_credentials.json"
    block = next(
        block for block in ENV_BLOCK.findall(text) if "CLOUD_ACCOUNT=" in block
    )
    assert command in text
    assert text.index(block) < text.index(command)
    assert "--overwrite" in text
    assert "before cloud login" in text
    assert "quii-helper --help" in text
    assert "Python API" in text
    assert "If `quii-helper --help` lists `bootstrap`" not in text


def test_missing_credentials_guidance_uses_installed_bootstrap() -> None:
    text = (ROOT / "docs/setup.md").read_text(encoding="utf-8")
    row = next(
        line
        for line in text.splitlines()
        if line.startswith("| Missing `data/stream_credentials.json`")
    )
    assert "quii-helper bootstrap --output data/stream_credentials.json" in row
    assert "--credentials FILE" in row
    assert "#first-run-fetch-and-save" in row
    assert "bootstrap example" not in row


@pytest.mark.parametrize("document", ["README.md", "docs/setup.md"])
def test_documented_cli_bootstrap_then_lan_without_cloud(
    document: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(os, "environ", {})
    text = (ROOT / document).read_text(encoding="utf-8")
    cloud_block = next(
        block for block in ENV_BLOCK.findall(text) if "CLOUD_ACCOUNT=" in block
    )
    cloud_values = dotenv_values(
        stream=StringIO(cloud_block), interpolate=False
    )
    assert set(cloud_values) == set(CLOUD_ENV)
    config_file = tmp_path / ".env"
    config_file.write_text(
        "\n".join(f"{name}={CLOUD_ENV[name]}" for name in cloud_values) + "\n",
        encoding="utf-8",
    )
    bootstrap = next(
        line
        for line in text.splitlines()
        if line.startswith("quii-helper bootstrap --output ")
    )
    rtsp = next(
        line
        for line in text.splitlines()
        if line.startswith("quii-helper rtsp --credentials ")
    )
    probes = [
        shlex.split(line)[1:]
        for line in text.splitlines()
        if line.startswith("quii-helper probe --credentials ")
    ]
    saved = CameraStreamCredentials(
        "synthetic-device", "K" * 32, "synthetic-auth"
    )
    with (
        patch.object(
            Camera,
            "fetch_stream_credentials",
            autospec=True,
            return_value=saved,
        ) as fetch,
        patch.object(cli, "_serve_lan_rtsp", return_value=0) as serve,
        patch.object(cli, "run_probe", autospec=True, return_value=0) as probe,
    ):
        assert cli.main(shlex.split(bootstrap)[1:]) == 0
        fetch.assert_called_once()
        assert fetch.call_args.args[0].config.connection_mode == "cloud"
        serve.assert_not_called()
        assert (
            CameraStreamCredentials.load("data/stream_credentials.json")
            == saved
        )
        lan_block = next(
            block
            for block in ENV_BLOCK.findall(text)
            if "CAMERA_DEVICE_HOST=" in block
        )
        config_file.write_text(lan_block, encoding="utf-8")
        for args in probes:
            assert cli.main(args) == 0
        serve.assert_not_called()
        assert cli.main(shlex.split(rtsp)[1:]) == 0
        fetch.assert_called_once()
    serve.assert_called_once()
    config = serve.call_args.args[0]
    assert config.connection_mode == "lan"
    assert config.device_host == "192.0.2.10"
    assert config.stream_key == saved.stream_key
    assert config.auth_code == saved.auth_code
    assert config.channel == 1 and config.stream == 2
    assert not config.cloud_account and not config.cloud_password
    expected = [call(config, 10, json_output=False)]
    if document == "docs/setup.md":
        expected.append(call(config, 15, json_output=True))
    assert probe.call_args_list == expected


@pytest.mark.parametrize("document", ["README.md", "docs/setup.md"])
def test_later_run_documents_only_local_settings(
    document: str, tmp_path: Path
) -> None:
    text = (ROOT / document).read_text(encoding="utf-8")
    block = next(
        block
        for block in ENV_BLOCK.findall(text)
        if "CAMERA_DEVICE_HOST=" in block
    )
    values = dotenv_values(stream=StringIO(block), interpolate=False)
    assert set(values) == {
        "CAMERA_CONNECTION_MODE",
        "CAMERA_DEVICE_HOST",
        "CAMERA_STREAM_PORT",
        "CAMERA_CHANNEL",
        "CAMERA_STREAM",
    }
    config = load_config(
        project_root=tmp_path,
        env={
            name: value for name, value in values.items() if value is not None
        },
    )
    assert values["CAMERA_STREAM"] == "low"
    assert config.stream == 2
    saved = CameraStreamCredentials(
        "synthetic-device", "K" * 32, "synthetic-auth"
    )
    camera = Camera(config=saved.lan_config(config))
    assert camera.config.connection_mode == "lan"
    assert camera.config.device_host == "192.0.2.10"
    assert not camera.config.cloud_account
    assert not camera.config.cloud_password
    assert not camera.config.auth_url


def test_media_index_distinguishes_new_and_existing_previews():
    index = (ROOT / "docs" / "README.md").read_text(encoding="utf-8")
    rows = index.splitlines()
    assert any(
        "camera.probe()" in r and "api.md#lan-stream-probe" in r for r in rows
    )
    assert any(
        "session.stats" in r and "api.md#live-session-statistics" in r
        for r in rows
    )


def test_all_runnable_examples_are_listed_in_api_guide() -> None:
    text = (ROOT / "docs/api.md").read_text(encoding="utf-8")
    example_table = text.split("## Application Entry Point", 1)[1]
    documented = set(
        re.findall(
            r"^\| `python -m examples\.([a-z_]+)` \|",
            example_table,
            re.MULTILINE,
        )
    )
    runnable = {
        example.stem
        for example in (ROOT / "examples").glob("*.py")
        if example.stem != "__init__"
    }
    assert documented == runnable


@pytest.mark.parametrize("name", ["snapshot", "save_video", "serve_rtsp"])
def test_lan_examples_identify_environment_credentials(name: str) -> None:
    guide = (ROOT / "docs/api.md").read_text(encoding="utf-8")
    row = next(
        line
        for line in guide.splitlines()
        if line.startswith(f"| `python -m examples.{name}` |")
    )
    source = (ROOT / "examples" / f"{name}.py").read_text(encoding="utf-8")
    doc = ast.get_docstring(ast.parse(source))
    assert doc
    for field in ("STREAM_KEY", "AUTH_CODE"):
        assert field in row and field in doc


@pytest.mark.parametrize(
    "document", ["README.md", "docs/api.md", "docs/setup.md"]
)
def test_documented_saved_key_rtsp_stays_lan_with_cloud_settings(
    document: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("CAMERA_CONNECTION_MODE", "cloud")
    saved = CameraStreamCredentials(
        "synthetic-device", "K" * 32, "synthetic-auth"
    )
    config = AutonomousConfig(
        connection_mode="cloud", device_host="192.0.2.10"
    )
    blocks = PYTHON_BLOCK.findall(
        (ROOT / document).read_text(encoding="utf-8")
    )
    sources = [block for block in blocks if "camera.serve_rtsp(" in block]
    assert sources
    with (
        patch("quii_helper.load_config", return_value=config),
        patch(
            "quii_helper.CameraStreamCredentials.load", return_value=saved
        ) as load,
        patch.object(Camera, "serve_rtsp", autospec=True) as serve,
        patch.object(
            Camera,
            "fetch_stream_credentials",
            side_effect=AssertionError("bootstrap forbidden"),
        ),
        patch(
            "quii_helper.camera.connection.session.fetch_runtime_credentials",
            side_effect=AssertionError("cloud forbidden"),
        ),
        patch("builtins.print"),
    ):
        for source in sources:
            load.reset_mock()
            serve.reset_mock()
            exec(compile(source, document, "exec"), {})
            load.assert_called_once_with("data/stream_credentials.json")
            serve.assert_called_once()
            camera = serve.call_args.args[0]
            assert camera.config.connection_mode == "lan"
            assert camera.config.stream_key == saved.stream_key
            assert camera.config.auth_code == saved.auth_code
            assert camera.config.device_id == saved.device_id
    assert config.connection_mode == "cloud"


@pytest.mark.parametrize(
    "document",
    [
        "README.md",
        "docs/setup.md",
        "docs/api.md",
        "docs/audio.md",
        "docs/archive-api.md",
    ],
)
def test_saved_json_examples_reject_another_device(document: str) -> None:
    source = next(
        block
        for block in PYTHON_BLOCK.findall(
            (ROOT / document).read_text(encoding="utf-8")
        )
        if "CameraStreamCredentials.load(" in block
    )
    config = AutonomousConfig(device_id="configured-device")
    saved = CameraStreamCredentials("other-device", "K" * 32, "test-auth")
    with (
        patch("quii_helper.load_config", return_value=config),
        patch("quii_helper.CameraStreamCredentials.load", return_value=saved),
        patch("quii_helper.Camera", autospec=True) as camera_cls,
        pytest.raises(ConfigurationError, match="DEVICE_ID"),
    ):
        exec(compile(source, document, "exec"), {})
    camera_cls.assert_not_called()


@pytest.mark.parametrize("use_file", [False, True])
def test_archive_guide_uses_selected_channel_and_local_auth(
    use_file: bool,
) -> None:
    document = ROOT / "docs/archive-api.md"
    section = document.read_text(encoding="utf-8").split(
        "## Local Archive Observations", 1
    )[1]
    direct, from_file, poll = PYTHON_BLOCK.findall(section)[:3]
    config = AutonomousConfig(
        connection_mode="cloud",
        device_host="192.0.2.10",
        auth_code="configured-auth" if not use_file else "",
        channel=2,
    )
    saved = CameraStreamCredentials("test-device", "K" * 32, "file-auth")
    with (
        patch("quii_helper.load_config", return_value=config),
        patch(
            "quii_helper.CameraStreamCredentials.load", return_value=saved
        ) as load,
        patch.object(
            Camera, "watch_archive_events", autospec=True, return_value=()
        ) as watch,
    ):
        source = (from_file if use_file else direct) + "\n" + poll
        exec(compile(source, str(document), "exec"), {})
    assert load.call_count == int(use_file)
    watch.assert_called_once()
    camera = watch.call_args.args[0]
    assert watch.call_args.kwargs["channel_id"] == 2
    assert camera.config.connection_mode == "lan"
    assert not camera.config.stream_key
    assert camera.config.auth_code == (
        saved.auth_code if use_file else config.auth_code
    )


def test_experimental_interfaces_match_public_docstrings() -> None:
    guide = (ROOT / "docs/stability.md").read_text(encoding="utf-8")
    section = guide.split("## Experimental Interfaces\n", 1)[1].split(
        "\n## ", 1
    )[0]
    documented = {
        name
        for row in section.splitlines()
        if row.startswith("| ")
        for name in re.findall(r"`([\w.]+)(?:\(\))?`", row)
    }
    marked = {
        name
        for name, obj in public_objects(root_exports()).items()
        if (inspect.getdoc(obj) or "").startswith("Experimental:")
    }
    assert documented
    assert documented == marked


def test_api_method_tables_match_camera_signatures() -> None:
    text = "\n\n".join(
        (ROOT / "docs" / name).read_text(encoding="utf-8")
        for name in ("api.md", "audio.md", "archive-api.md")
    )
    tables = re.findall(
        r"^\| Method \|.*?(?=\n\n|\Z)",
        text,
        re.MULTILINE | re.DOTALL,
    )
    documented: set[str] = set()
    for signature, purpose in METHOD_ROW.findall("\n".join(tables)):
        call = ast.parse(signature, mode="eval").body
        assert isinstance(call, ast.Call) and isinstance(call.func, ast.Name)
        name = call.func.id
        method = getattr(Camera, name, None)
        assert callable(method), f"documented Camera.{name} does not exist"
        experimental = (inspect.getdoc(method) or "").startswith(
            "Experimental:"
        )
        assert purpose.startswith("Experimental:") == experimental, name
        documented.add(name)
        if (
            call.args
            and isinstance(call.args[0], ast.Constant)
            and call.args[0].value is Ellipsis
        ):
            continue
        inspect.signature(method).bind(
            None,
            *(object() for _ in call.args),
            **{keyword.arg: object() for keyword in call.keywords},
        )
    public = {
        name
        for name, _ in inspect.getmembers(Camera, inspect.isfunction)
        if not name.startswith("_")
    }
    assert documented == public


def test_setup_documents_every_environment_template_key() -> None:
    template = (ROOT / ".env.example").read_text(encoding="utf-8")
    setup = (ROOT / "docs/setup.md").read_text(encoding="utf-8")
    keys = re.findall(r"^([A-Z_]+)=", template, re.MULTILINE)
    assert keys
    assert all(f"`{key}`" in setup for key in keys)


def test_api_documents_every_constructor_parameter() -> None:
    text = (ROOT / "docs/api.md").read_text(encoding="utf-8")
    for name in inspect.signature(Camera).parameters:
        assert (
            f"`{name}`" in text
        ), f"missing Camera constructor option: {name}"


def test_documented_device_error_matches_cli_example(capsys) -> None:
    guide = (ROOT / "docs/api.md").read_text(encoding="utf-8")
    source = next(
        block
        for block in PYTHON_BLOCK.findall(guide)
        if "result = camera.get_wifi_list()" in block
    )
    camera = Mock(spec=Camera)
    result = CameraDeviceWifiListInfo(error=-8)
    camera.get_wifi_list.return_value = result
    exec(compile(source, "docs/api.md", "exec"), {"camera": camera})
    message = capsys.readouterr().out.strip()
    assert message == "[-8] Account is inactive."
    assert message in guide
    error = result.error_info
    assert error is not None
    detail = f"Device error [{error.code}] {error.name}: {error.message}"
    assert detail in (ROOT / "docs/archive-cli.md").read_text(encoding="utf-8")


@pytest.mark.parametrize(
    "error,completed,record_count,failed",
    [
        (0, True, 0, False),
        (0, True, 2, False),
        (0, False, 1, True),
        (-1, True, 1, True),
        (1, True, 1, True),
        (-1, False, 0, True),
    ],
)
def test_archive_download_example_checks_status_before_downloading(
    error: int, completed: bool, record_count: int, failed: bool
) -> None:
    source = next(
        block
        for block in PYTHON_BLOCK.findall(
            (ROOT / "docs/archive-api.md").read_text(encoding="utf-8")
        )
        if "pictures = camera.list_record_files(" in block
    )
    records = [
        CameraDeviceRecordFileInfo(
            file_name=f"synthetic-{index}", file_type="picture"
        )
        for index in range(record_count)
    ]
    camera = Mock(spec=Camera)
    camera.config = AutonomousConfig(channel=2)
    camera.list_record_files.return_value = CameraDeviceRecordListInfo(
        error=error, completed=completed, records=records
    )
    reason = (
        f"Device error [{error}] " if error else "Archive search incomplete"
    )
    with (
        pytest.raises(QuiiConnectionError, match=re.escape(reason))
        if failed
        else nullcontext()
    ):
        exec(
            compile(source, "docs/archive-api.md", "exec"), {"camera": camera}
        )
    camera.list_record_files.assert_called_once_with(
        start_time="2026-10-29t00:00:00z",
        end_time="2026-10-29t23:59:59z",
        channel_id=2,
        file_type="picture",
    )
    assert camera.download_record.call_args_list == (
        [] if failed else [call(record) for record in records]
    )


@pytest.mark.parametrize(
    "document", DOCUMENTS, ids=lambda p: str(p.relative_to(ROOT))
)
def test_python_examples_use_mocked_public_api(
    document: Path, tmp_path: Path
) -> None:
    blocks = PYTHON_BLOCK.findall(document.read_text(encoding="utf-8"))
    with (
        patch("quii_helper.Camera", autospec=True) as camera_cls,
        patch("quii_helper.CameraStreamCredentials", autospec=True),
        patch("quii_helper.load_config", return_value=AutonomousConfig()),
        patch(
            "dotenv.dotenv_values",
            side_effect=AssertionError("private env read"),
        ),
        patch(
            "dotenv.load_dotenv",
            side_effect=AssertionError("private env load"),
        ),
        patch("loguru.logger.enable"),
        patch("builtins.print"),
    ):
        camera_cls.return_value.config = AutonomousConfig(channel=2)
        camera_cls.return_value.list_record_files.return_value = (
            CameraDeviceRecordListInfo(error=0, completed=True)
        )
        for block in blocks:
            assert (
                black.format_str(
                    block,
                    mode=black.Mode(
                        line_length=79,
                        target_versions={black.TargetVersion.PY310},
                    ),
                )
                == block
            ), f"unformatted Python example in {document}"
            code = compile(ast.parse(block), str(document), "exec")
            exec(
                code,
                {
                    "camera": camera_cls.return_value,
                    "__file__": str(tmp_path / "app.py"),
                },
            )
