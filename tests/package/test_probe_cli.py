"""CLI measurements use synthetic QUII packets and a loopback peer only."""

import json
import os
from dataclasses import asdict
from pathlib import Path
from unittest.mock import Mock

import pytest

from quii_helper import Camera, QuiiConnectionError, cli, load_config
from quii_helper.camera.runtime import probe
from tests.camera.test_lan_media import local_camera
from tests.media.audio.test_frames import audio_cpacket
from tests.media.frames.test_parsing import _cpacket
from tests.media.h264.test_geometry import ANAMORPHIC
from tests.protocols.tcp.test_lan_session import (
    KEY,
    ScriptedSocket,
    command,
    media,
)

HOST = "192.0.2.10"
AUTH = "private-auth"
VIDEO = _cpacket(b"private-video", fps_raw=100)


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(
        os,
        "environ",
        {
            "CAMERA_DEVICE_HOST": HOST,
            "STREAM_KEY": KEY,
            "AUTH_CODE": AUTH,
            "CAMERA_CHANNEL": "2",
            "CAMERA_STREAM": "high",
        },
    )
    monkeypatch.setattr(cli, "Camera", Mock(side_effect=AssertionError))
    monkeypatch.setattr("subprocess.Popen", Mock(side_effect=AssertionError))


def camera(monkeypatch, *packets):
    """Advance the observation clock one second per synthetic socket timeout."""
    sock = ScriptedSocket()
    sock.chunks.extend(packets)
    connect = Mock(return_value=sock)
    monkeypatch.setattr("socket.create_connection", connect)
    now = 100.0
    monkeypatch.setattr(probe, "monotonic", lambda: now)
    read = sock.recv

    def recv(size):
        nonlocal now
        if not sock.chunks:
            sock.chunks.append(TimeoutError())
        try:
            return read(size)
        except TimeoutError:
            now += 1
            raise

    sock.recv = recv
    return connect, sock


@pytest.mark.parametrize("with_video", [False, True])
def test_python_report_matches_cli_json(monkeypatch, capsys, with_video):
    payload = audio_cpacket(b"private-sound", channels=0)
    if with_video:
        payload += _cpacket(ANAMORPHIC, height=1080)
    packets = [command(), media(payload), TimeoutError(), media(payload)]
    connect, sock = camera(monkeypatch, *packets)
    report = Camera(config=load_config(load_env_file=False)).probe()
    connect.assert_called_once()
    assert sock.closed and len(sock.sent) == 2
    assert capsys.readouterr() == ("", "")
    assert report.seconds == 10
    assert report.status == ("ok" if with_video else "no_video")
    assert report.video.stream_fps == (1.0 if with_video else None)
    assert report.audio.frames == 2
    assert report.audio.effective_channels == 1
    assert not list(Path.cwd().iterdir())

    camera(monkeypatch, *packets)
    assert cli.main(["probe", "--json"]) == (0 if with_video else 1)
    output = capsys.readouterr().out
    assert asdict(report) == json.loads(output)
    for secret in (HOST, KEY, AUTH, "private-", str(Path.cwd())):
        assert secret not in output and secret not in repr(report)


@pytest.mark.parametrize("use_cli", [False, True])
def test_keepalive_timeout_after_video_is_not_a_completed_probe(
    monkeypatch, capsys, use_cli
):
    connect, sock = camera(monkeypatch, command(), media(VIDEO))
    monkeypatch.setattr(
        "quii_helper.protocols.tcp.live.session.time",
        Mock(monotonic=probe.monotonic),
    )
    sock.sendall = Mock(side_effect=[None, None, TimeoutError(), None])
    if use_cli:
        assert cli.main(["probe", "--seconds", "15", "--json"]) == 1
        assert json.loads(capsys.readouterr().out) == {
            "schema_version": 1,
            "status": "transport_error",
        }
    else:
        with pytest.raises(QuiiConnectionError) as error:
            Camera(config=load_config(load_env_file=False)).probe(seconds=15)
        assert isinstance(error.value.__cause__, TimeoutError)
    connect.assert_called_once()
    assert sock.closed and sock.sendall.call_count == 3


def test_single_preview_redacted_json_with_compound_and_split_packets(
    monkeypatch, capsys, tmp_path
):
    path = cli.CameraStreamCredentials("private-id", KEY, AUTH).save(
        "private-pair.json"
    )
    before = path.read_bytes()
    monkeypatch.setenv("STREAM_KEY", "bad")
    monkeypatch.setenv("CLOUD_PASSWORD", "private-password")
    audio = audio_cpacket(b"private-audio", codec=5, channels=0)
    connect, sock = camera(
        monkeypatch,
        command(),
        media(VIDEO[:25]),
        media(VIDEO[25:] + audio + VIDEO),
        TimeoutError(),
        TimeoutError(),
        media(
            audio + _cpacket(b"private-p", frame_tag=0xE0, width=0, height=0)
        ),
        media(VIDEO[:21]),
    )
    assert (
        cli.main(
            ["probe", "--credentials", str(path), "--seconds", "3", "--json"]
        )
        == 0
    )
    connect.assert_called_once()
    assert connect.call_args.args[0] == (HOST, 34567)
    assert len(sock.sent) == 2  # Setup and play, no other session or talk.
    assert sock.closed
    assert path.read_bytes() == before
    assert list(tmp_path.iterdir()) == [path.resolve()]
    captured = capsys.readouterr()
    assert captured.err == ""
    for secret in (HOST, KEY, "private-", str(tmp_path), "6AA12345"):
        assert secret not in captured.out
    report = json.loads(captured.out)
    assert report == {
        "schema_version": 1,
        "status": "ok",
        "channel": 2,
        "stream": 1,
        "seconds": 3,
        "video": {
            "frames": 3,
            "codec": "h264",
            "width": 960,
            "height": 576,
            "sample_aspect_ratio": None,
            "display_aspect_ratio": None,
            "display_width": None,
            "display_height": None,
            "measured_fps": 1.0,
            "stream_fps": 1.0,
            "first_frame_seconds": 0.0,
            "last_frame_seconds": 2.0,
            "gaps": 2,
            "max_gap_seconds": 2.0,
        },
        "audio": {
            "frames": 2,
            "status": "supported",
            "codec": "g711_mulaw",
            "sample_rate": 8000,
            "raw_channels": 0,
            "effective_channels": 1,
            "format_changed": False,
            "first_frame_seconds": 0.0,
            "last_frame_seconds": 2.0,
            "gaps": 2,
            "max_gap_seconds": 2.0,
        },
    }


@pytest.mark.parametrize(
    "packet,status,channels",
    [
        (b"", "not_observed", None),
        (audio_cpacket(channels=0), "supported", 1),
        (audio_cpacket(codec=9), "unsupported", 1),
        (audio_cpacket(codec=6, channels=2), "unsupported", 2),
        (audio_cpacket(sample_rate=16000), "unsupported", 1),
        (audio_cpacket(codec=9, channels=0), "invalid", None),
        (audio_cpacket(ms=1000), "invalid", None),
        (audio_cpacket(codec=9) + audio_cpacket(), "mixed", 1),
    ],
)
def test_audio_outcome_does_not_hide_video(
    packet, status, channels, monkeypatch, capsys
):
    _, sock = camera(monkeypatch, TimeoutError(), media(VIDEO + packet))
    assert cli.main(["probe", "--json"]) == 0
    assert sock.closed
    report = json.loads(capsys.readouterr().out)
    assert report["seconds"] == 10
    assert report["video"]["stream_fps"] is None
    assert report["video"]["first_frame_seconds"] == 1
    assert report["video"]["gaps"] == 1
    assert report["video"]["max_gap_seconds"] == 9
    audio = report["audio"]
    assert audio["status"] == status
    assert audio["effective_channels"] == channels
    if not packet:
        assert audio["frames"] == audio["gaps"] == 0
        assert audio["max_gap_seconds"] is None
        assert audio["format_changed"] is False


@pytest.mark.parametrize(
    "later,changed,status",
    [
        (audio_cpacket(), False, "supported"),
        (audio_cpacket(codec=5), True, "supported"),
        (audio_cpacket(codec=5) + audio_cpacket(), True, "supported"),
        (audio_cpacket(sample_rate=16000), True, "mixed"),
        (audio_cpacket(channels=2), True, "mixed"),
        (audio_cpacket(ms=1000) + audio_cpacket(), False, "mixed"),
        (audio_cpacket(ms=1000) + audio_cpacket(codec=5), True, "mixed"),
    ],
    ids=[
        "normalized-mono",
        "codec",
        "codec-reverted",
        "sample-rate",
        "channels",
        "invalid-between-equal",
        "invalid-between-different",
    ],
)
def test_probe_tracks_changes_between_valid_audio_formats(
    monkeypatch, capsys, later, changed, status
):
    packets = [media(VIDEO + audio_cpacket(channels=0)), media(later)]
    camera(monkeypatch, *packets)
    assert cli.main(["probe", "--json"]) == 0
    audio = json.loads(capsys.readouterr().out)["audio"]
    assert audio["status"] == status
    assert audio["format_changed"] is changed

    camera(monkeypatch, *packets)
    assert cli.main(["probe"]) == 0
    output = capsys.readouterr().out
    assert ("Audio format changed" in output) is changed


@pytest.mark.parametrize("as_json", [True, False])
def test_sps_geometry_survives_fragmentation_and_dimensionless_delta_frames(
    monkeypatch, capsys, as_json
):
    first = _cpacket(ANAMORPHIC, height=1080)
    delta = _cpacket(b"private", frame_tag=0xE0, width=0, height=0)
    camera(monkeypatch, media(first[:27]), media(first[27:] + delta))
    assert cli.main(["probe", "--json"] if as_json else ["probe"]) == 0
    output = capsys.readouterr().out
    if as_json:
        video = json.loads(output)["video"]
        assert (video["width"], video["height"]) == (960, 1080)
        assert video["sample_aspect_ratio"] == "2:1"
        assert video["display_aspect_ratio"] == "16:9"
        assert (video["display_width"], video["display_height"]) == (
            1920,
            1080,
        )
    else:
        assert "960x1080" in output
        assert "SAR: 2:1 | DAR: 16:9 | Display: 1920x1080" in output


@pytest.mark.parametrize(
    "later",
    [
        _cpacket(b"\x00\x00\x01\x67bad", height=1080),
        _cpacket(b"new-size", width=640, height=480),
        _cpacket(ANAMORPHIC, height=1080, codec=0x20),
        _cpacket(ANAMORPHIC, height=576),  # CPacket disagrees with SPS.
    ],
)
def test_probe_never_mixes_geometry_across_profiles(
    monkeypatch, capsys, later
):
    camera(monkeypatch, media(_cpacket(ANAMORPHIC, height=1080) + later))
    assert cli.main(["probe", "--json"]) == 0
    video = json.loads(capsys.readouterr().out)["video"]
    assert video["frames"] == 2
    assert (
        video["sample_aspect_ratio"] is video["display_aspect_ratio"] is None
    )
    assert video["display_width"] is video["display_height"] is None


def test_readable_report_does_not_use_nominal_fps(monkeypatch, capsys):
    camera(
        monkeypatch,
        media(
            _cpacket(b"private-video", codec=0x20) + audio_cpacket(channels=0)
        ),
    )
    assert cli.main(["probe", "--seconds", "2"]) == 0
    output = capsys.readouterr().out
    for fragment in (
        "channel 2",
        "stream 1",
        "h265",
        "960x576",
        "SAR: N/A | DAR: N/A | Display: N/A",
        "0.50 measured FPS",
        "N/A stream FPS",
        "g711_alaw",
        "8000 Hz",
        "0 raw, 1 effective",
        "gaps >=1s: 1",
    ):
        assert fragment in output
    assert HOST not in output and "private-" not in output
    assert not list(Path.cwd().iterdir())


def test_no_video_has_no_inferred_geometry(monkeypatch, capsys):
    camera(monkeypatch, media(audio_cpacket()))
    assert cli.main(["probe"]) == 1
    output = capsys.readouterr().out
    assert "no complete frames" in output
    assert "SAR:" not in output and "Display:" not in output


@pytest.mark.parametrize("json_output", [False, True])
def test_stream_fps_excludes_startup_and_tail_but_keeps_internal_gaps(
    monkeypatch, capsys, json_output
):
    camera(
        monkeypatch,
        TimeoutError(),
        media(VIDEO + VIDEO),
        TimeoutError(),
        TimeoutError(),
        media(VIDEO + VIDEO),
    )
    args = ["probe", "--seconds", "5"]
    if json_output:
        args.append("--json")
    assert cli.main(args) == 0
    output = capsys.readouterr().out
    if json_output:
        video = json.loads(output)["video"]
        assert video["measured_fps"] == 0.8
        assert video["stream_fps"] == 1.5
    else:
        assert "0.80 measured FPS | 1.50 stream FPS" in output


@pytest.mark.parametrize(
    "frames,first,last,measured,stream",
    [
        (118, 4.129, 9.968, 11.8, 20.04),  # Tantos panel 2, high
        (135, 3.268, 9.967, 13.5, 20.0),  # Tantos panel 2, low
        (2, 0.0004, 0.0506, 0.2, 19.92),  # Before millisecond rounding
    ],
)
def test_video_rates_use_unrounded_arrival_intervals(
    frames, first, last, measured, stream
):
    video = probe._Video()
    for i in range(frames):
        video.received(first + (last - first) * i / (frames - 1))
    result = video.result(10)
    assert result.measured_fps == measured
    assert result.stream_fps == stream


def test_single_batch_has_no_measurable_stream_rate(monkeypatch, capsys):
    camera(monkeypatch, media(VIDEO + VIDEO))
    assert cli.main(["probe", "--json"]) == 0
    video = json.loads(capsys.readouterr().out)["video"]
    assert video["frames"] == 2
    assert video["measured_fps"] == 0.2
    assert video["stream_fps"] is None


def test_loopback_timeout_closes_socket_without_video(monkeypatch, capsys):
    monkeypatch.setenv("CAMERA_DEVICE_HOST", "127.0.0.1")
    with local_camera([media(audio_cpacket())]) as (port, closed):
        monkeypatch.setenv("CAMERA_STREAM_PORT", str(port))
        assert cli.main(["probe", "--seconds", "1", "--json"]) == 1
        assert closed.wait(2)
    result = json.loads(capsys.readouterr().out)
    assert result["status"] == "no_video"
    assert result["video"]["frames"] == 0
    assert result["video"]["measured_fps"] == 0.0
    assert result["video"]["stream_fps"] is None
    assert result["audio"]["frames"] == 1


def test_last_read_uses_remaining_budget_and_excludes_late_frame(
    monkeypatch, capsys
):
    _, sock = camera(monkeypatch, media(VIDEO), media(VIDEO + audio_cpacket()))
    now = 0.0
    monkeypatch.setattr(probe, "monotonic", lambda: now)
    receive = probe.LanTcpSession.recv_message
    budgets = []

    def timed_receive(session, *, timeout):
        nonlocal now
        budgets.append(timeout)
        now += 0.75
        return receive(session, timeout=timeout)

    monkeypatch.setattr(probe.LanTcpSession, "recv_message", timed_receive)
    assert cli.main(["probe", "--seconds", "1", "--json"]) == 0
    assert sock.closed
    assert budgets == [1, 0.25]
    report = json.loads(capsys.readouterr().out)
    assert report["video"]["frames"] == 1
    assert report["video"]["max_gap_seconds"] == 0.25
    assert report["audio"]["status"] == "not_observed"


@pytest.mark.parametrize(
    "error,status,code",
    [
        (TimeoutError(), "transport_error", 1),
        (KeyboardInterrupt(), "interrupted", 130),
    ],
)
def test_setup_failure_closes_socket_before_play(
    error, status, code, monkeypatch, capsys
):
    connect, sock = camera(monkeypatch)
    sock.chunks.appendleft(error)
    assert cli.main(["probe", "--json"]) == code
    assert connect.call_args.kwargs["timeout"] <= 8
    assert sock.closed and len(sock.sent) == 1
    assert json.loads(capsys.readouterr().out)["status"] == status


@pytest.mark.parametrize(
    "packets,status,exit_code",
    [
        ([KeyboardInterrupt()], "interrupted", 130),
        ([media(VIDEO), KeyboardInterrupt()], "interrupted", 130),
        ([command(status=1)], "rejected", 1),
        ([command(corrupt_sha=True)], "preview_failed", 1),
        ([media(VIDEO), b""], "transport_error", 1),
        ([ConnectionError("private-address")], "transport_error", 1),
    ],
)
def test_failed_window_closes_socket_and_never_retries(
    packets, status, exit_code, monkeypatch, capsys
):
    connect, sock = camera(monkeypatch, *packets)
    assert cli.main(["probe", "--json"]) == exit_code
    assert sock.closed
    connect.assert_called_once()
    captured = capsys.readouterr()
    assert not captured.err
    assert json.loads(captured.out) == {"schema_version": 1, "status": status}


def test_connect_error_is_redacted(monkeypatch, capsys):
    connect = Mock(side_effect=ConnectionRefusedError(HOST + AUTH))
    monkeypatch.setattr("socket.create_connection", connect)
    assert cli.main(["probe", "--json"]) == 1
    connect.assert_called_once()
    captured = capsys.readouterr()
    assert not captured.err
    assert json.loads(captured.out) == {
        "schema_version": 1,
        "status": "connect_failed",
    }


@pytest.mark.parametrize(
    "setting,value",
    [
        ("CAMERA_CONNECTION_MODE", "cloud"),
        ("CAMERA_DEVICE_HOST", "private.example.com"),
        ("STREAM_KEY", ""),
        ("AUTH_CODE", ""),
    ],
)
def test_bad_configuration_never_connects(setting, value, monkeypatch, capsys):
    connect, _ = camera(monkeypatch)
    monkeypatch.setenv(setting, value)
    assert cli.main(["probe", "--json"]) == 1
    connect.assert_not_called()
    captured = capsys.readouterr()
    assert not captured.err
    assert json.loads(captured.out) == {
        "schema_version": 1,
        "status": "configuration_error",
    }


@pytest.mark.parametrize("value", ["0", "-1", "61", "0.5", "private-value"])
def test_invalid_duration_rejected_before_settings(value, monkeypatch, capsys):
    monkeypatch.setattr(
        cli, "_load_lan_config", Mock(side_effect=AssertionError)
    )
    with pytest.raises(SystemExit) as exc:
        cli.main(["probe", "--seconds", value])
    assert exc.value.code == 2
    assert "private-value" not in capsys.readouterr().err
