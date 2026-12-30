"""Public LAN probe contract with a local peer or a scripted socket only."""

from dataclasses import FrozenInstanceError
from unittest.mock import Mock

import pytest

from quii_helper import (
    Camera,
    CameraProbeAudio,
    CameraProbeResult,
    CameraProbeVideo,
    ConfigurationError,
    QuiiConnectionError,
)
from tests.camera.test_lan_media import local_camera
from tests.media.audio.test_frames import audio_cpacket
from tests.media.frames.test_parsing import _cpacket
from tests.media.h264.test_geometry import ANAMORPHIC
from tests.protocols.tcp.test_lan_session import (
    ScriptedSocket,
    command,
    config,
    media,
)


@pytest.fixture(autouse=True)
def forbid_unrelated_io(monkeypatch):
    forbidden = Mock(side_effect=AssertionError("unexpected side effect"))
    monkeypatch.setattr(
        "quii_helper.camera.connection.session.fetch_runtime_credentials",
        forbidden,
    )
    monkeypatch.setattr("quii_helper.camera.api.request_open_door", forbidden)
    monkeypatch.setattr("subprocess.Popen", forbidden)
    yield
    forbidden.assert_not_called()


def test_loopback_probe_returns_immutable_tracks_and_releases_slot(tmp_path):
    video = _cpacket(ANAMORPHIC, height=1080)
    packets = [media(video[:20]), media(video[20:] + audio_cpacket())]
    with local_camera(packets) as (port, closed):
        camera = Camera(
            config=config(stream_port=port),
            channel=2,
            stream_quality="low",
            data_dir=tmp_path,
        )
        report = camera.probe(seconds=1)
        assert closed.wait(2)
    assert not list(tmp_path.iterdir())
    assert isinstance(report, CameraProbeResult)
    assert isinstance(report.video, CameraProbeVideo)
    assert isinstance(report.audio, CameraProbeAudio)
    assert (report.channel, report.stream, report.seconds) == (2, 2, 1)
    assert report.status == "ok"
    assert report.video.frames == 1
    assert report.video.measured_fps == 1
    assert report.video.stream_fps is None
    assert report.video.sample_aspect_ratio == "2:1"
    assert report.video.display_width == 1920
    assert report.audio.status == "supported"
    assert report.audio.codec == "g711_alaw"
    for obj, attr in (
        (report, "status"),
        (report.video, "frames"),
        (report.audio, "frames"),
    ):
        with pytest.raises(FrozenInstanceError):
            setattr(obj, attr, None)


@pytest.mark.parametrize("seconds", [0, -1, 61, True, False, 1.0, "10", None])
def test_reject_invalid_window_before_connect(monkeypatch, seconds):
    connect = Mock(side_effect=AssertionError)
    monkeypatch.setattr("socket.create_connection", connect)
    with pytest.raises(ValueError, match="1 to 60"):
        Camera(config=config()).probe(seconds=seconds)
    connect.assert_not_called()


@pytest.mark.parametrize(
    "overrides",
    [
        {"connection_mode": "cloud"},
        {"device_host": "example.invalid"},
        {"stream_key": ""},
        {"auth_code": ""},
        {"connect_timeout": float("inf")},
    ],
)
def test_reject_invalid_lan_before_connect(monkeypatch, overrides):
    connect = Mock(side_effect=AssertionError)
    monkeypatch.setattr("socket.create_connection", connect)
    with pytest.raises(ConfigurationError):
        Camera(config=config(**overrides)).probe()
    connect.assert_not_called()


@pytest.mark.parametrize(
    "packets, error",
    [
        ([command(status=1)], QuiiConnectionError),
        ([media(_cpacket(b"video")), b""], QuiiConnectionError),
        ([KeyboardInterrupt()], KeyboardInterrupt),
    ],
)
def test_aborted_probe_closes_without_partial_report_or_retry(
    monkeypatch, packets, error
):
    sock = ScriptedSocket()
    sock.chunks.extend(packets)
    connect = Mock(return_value=sock)
    monkeypatch.setattr("socket.create_connection", connect)
    camera = Camera(config=config(connect_timeout=20))
    with pytest.raises(error):
        camera.probe(seconds=60)
    connect.assert_called_once()
    assert connect.call_args.kwargs["timeout"] == 8
    assert camera.config.connect_timeout == 20
    assert sock.closed
