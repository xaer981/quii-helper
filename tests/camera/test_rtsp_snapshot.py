"""Snapshots consume only frames published by the current preview."""

import subprocess
import threading
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace
from unittest.mock import MagicMock, Mock

import pytest

from quii_helper import (
    Camera,
    CameraCaptureError,
    MediaRenderError,
    QuiiConnectionError,
)
from quii_helper.camera.runtime import live
from quii_helper.camera.streaming import rtsp
from quii_helper.media.h264.io import ffmpeg
from quii_helper.preview.pipeline.config import (
    DEFAULT_PREVIEW_CAPTURE_SETTINGS,
)
from tests.camera.test_lan_media import (
    ANNEXB,
    camera_for,
    local_camera,
    when_snapshot_requested,
)
from tests.media.frames.test_parsing import _cpacket
from tests.protocols.tcp.test_lan_session import media

JPEG = b"\xff\xd8test\xff\xd9"
START = b"\x00\x00\x00\x01"


@pytest.fixture
def stream(tmp_path):
    with local_camera([media(_cpacket(ANNEXB))]) as (port, _):
        with camera_for(port, tmp_path).serve_rtsp(port=0) as session:
            assert session.server.video_ready.wait(2) and session.ready
            yield session


def test_snapshot_waits_for_fresh_idr_and_preserves_every_slice(
    stream, monkeypatch, tmp_path
):
    server = stream.server
    render = Mock(return_value=JPEG)
    monkeypatch.setattr(rtsp, "render_h264_jpeg", render)
    with pytest.raises(CameraCaptureError, match="keyframe"):
        stream.snapshot_bytes(timeout_seconds=0.01)
    render.assert_not_called()
    assert stream.ready and server.client_count == 0

    def publish():
        server.publish(START + b"\x41delta")
        server.publish(START + b"\x65a" + START + b"\x65b")
        server.publish(ANNEXB)

    when_snapshot_requested(stream, publish, monkeypatch)
    assert stream.snapshot_bytes() == JPEG
    assert render.call_args.args == (
        ANNEXB.replace(b"idr", b"a" + START + b"\x65b"),
    )
    assert not list(tmp_path.iterdir())
    assert stream.ready and server.client_count == 0


def test_cloud_snapshot_reuses_the_running_producer_without_login(
    tmp_path, monkeypatch
):
    connector = MagicMock()
    session = rtsp.CameraRtspStream(
        connector=connector,
        preview_settings=DEFAULT_PREVIEW_CAPTURE_SETTINGS,
        data_dir=tmp_path,
        status=Mock(),
        emit=Mock(),
        port=0,
        connection_mode="cloud",
    )
    release = threading.Event()

    def consume(*args):
        assert release.wait(3)
        session._feed_assembler_message(
            {
                "header": SimpleNamespace(packet_type=0xA0),
                "payload": _cpacket(ANNEXB),
            }
        )
        session._stop_event.wait(5)

    monkeypatch.setattr(session, "_consume_session_packets", consume)
    monkeypatch.setattr(rtsp, "render_h264_jpeg", Mock(return_value=JPEG))
    when_snapshot_requested(session, release.set, monkeypatch)
    with session:
        assert session.snapshot().read_bytes() == JPEG
        stats = session.stats
        assert stats["source"]["video"]["codec"] == "h264"
        assert stats["lifetime"]["video_frames"] == 1
        assert stats["lifetime"]["reconnect_attempts"] == 0
        connector.fetch_credentials.assert_called_once_with()
        connector.open_preview.assert_called_once()
        connector.create_lan_session.assert_not_called()
        assert session.ready


def test_snapshot_writes_only_jpeg_and_releases_names(
    stream, tmp_path, monkeypatch
):
    monkeypatch.chdir(tmp_path)
    when_snapshot_requested(
        stream, lambda: stream.server.publish(ANNEXB), monkeypatch
    )
    render = Mock(return_value=JPEG)
    monkeypatch.setattr(rtsp, "render_h264_jpeg", render)
    with pytest.raises(ValueError, match="suffix"):
        stream.snapshot("bad.mp4")
    render.assert_not_called()
    path = stream.snapshot("images/door")
    assert path == tmp_path / "images" / "door.jpg"
    assert path.read_bytes() == JPEG
    first, second = stream.snapshot(), stream.snapshot()
    assert first != second
    assert first.read_bytes() == second.read_bytes() == JPEG
    render.side_effect = MediaRenderError("bad frame")
    with pytest.raises(MediaRenderError):
        stream.snapshot(output_path=path)
    assert path.read_bytes() == JPEG
    assert set(tmp_path.rglob("*")) == {path.parent, path, first, second}


@pytest.mark.parametrize("interrupt", ["close", "suspend"])
def test_preview_loss_wakes_pending_snapshot_and_discards_decoder_state(
    stream, interrupt, monkeypatch
):
    server = stream.server
    waiting = threading.Event()
    when_snapshot_requested(stream, waiting.set, monkeypatch)
    render = Mock(return_value=JPEG)
    monkeypatch.setattr(rtsp, "render_h264_jpeg", render)
    with ThreadPoolExecutor(max_workers=1) as pool:
        pending = pool.submit(stream.snapshot_bytes, timeout_seconds=5)
        assert waiting.wait(2)
        with pytest.raises(RuntimeError, match="already in progress"):
            stream.snapshot_bytes()
        if interrupt == "close":
            stream.close()
        else:
            server.suspend_media()
        with pytest.raises(QuiiConnectionError, match="interrupted"):
            pending.result(timeout=2)
    with pytest.raises(QuiiConnectionError, match="active preview"):
        stream.snapshot_bytes()
    render.assert_not_called()
    if interrupt == "suspend":
        server.resume_media()
        with server.snapshot_request() as fresh:
            server.publish(START + b"\x65idr")
            assert not fresh.done()
            server.publish(ANNEXB.replace(b"sps", b"new-sps"))
            assert fresh.result(timeout=0) == ANNEXB.replace(
                b"sps", b"new-sps"
            )


def test_snapshot_shares_deadline_and_does_not_block_publisher(
    stream, monkeypatch
):
    clock = Mock(return_value=10.0)
    monkeypatch.setattr(rtsp, "time", SimpleNamespace(monotonic=clock))
    waiting, rendering, finish = (threading.Event() for _ in range(3))
    when_snapshot_requested(stream, waiting.set, monkeypatch)

    def encode(frame, *, timeout, square_pixels):
        assert square_pixels is False
        assert timeout == 2.0
        rendering.set()
        assert finish.wait(3)
        return JPEG

    monkeypatch.setattr(rtsp, "render_h264_jpeg", encode)
    with ThreadPoolExecutor(max_workers=1) as pool:
        result = pool.submit(stream.snapshot_bytes, timeout_seconds=5)
        try:
            assert waiting.wait(2)
            clock.return_value = 13.0
            stream.server.publish(ANNEXB)
            assert rendering.wait(2)
            sequence = stream.server.sequence_number
            stream.server.publish(ANNEXB)
            assert stream.server.sequence_number != sequence
        finally:
            finish.set()
        assert result.result(timeout=2) == JPEG


def test_invalid_timeout_and_producer_callback_fail_before_wait(
    stream, monkeypatch
):
    for timeout in (0, -1, True, float("nan"), float("inf"), None):
        with pytest.raises(ValueError, match="timeout_seconds"):
            stream.snapshot_bytes(timeout_seconds=timeout)
    monkeypatch.setattr(stream, "_thread", threading.current_thread())
    with pytest.raises(RuntimeError, match="producer"):
        stream.snapshot_bytes()


@pytest.mark.parametrize(
    "failure, message",
    [
        (FileNotFoundError(), "PATH"),
        (subprocess.TimeoutExpired("ffmpeg", 2), "timed out"),
        (subprocess.CalledProcessError(1, "ffmpeg"), "could not render"),
        (None, "complete JPEG"),
    ],
)
def test_render_failures_are_reported_without_partial_jpeg(
    failure, message, monkeypatch
):
    run = Mock(
        side_effect=failure, return_value=SimpleNamespace(stdout=JPEG[:-1])
    )
    monkeypatch.setattr(ffmpeg.subprocess, "run", run)
    with pytest.raises(MediaRenderError, match=message):
        ffmpeg.render_h264_jpeg(ANNEXB, timeout=2)
    assert run.call_args.kwargs["input"] == ANNEXB
    assert run.call_args.kwargs["timeout"] == 2


def test_standalone_cloud_jpeg_uses_one_preview_and_closes_before_render(
    tmp_path, monkeypatch
):
    camera = Camera(connection_mode="cloud", data_dir=tmp_path / "unused")
    connector = MagicMock()
    camera.connector = connector
    preview = connector.connect.return_value.__enter__.return_value
    packets = Mock(return_value=iter([b"packet"]))
    monkeypatch.setattr(live.TunnelPacketStream, "live_packets", packets)

    def process(processor, packet, *, phase):
        assert phase == "live" and packet == b"packet"
        assert not processor.store_media_messages
        assert not processor.artifacts.diagnostics_enabled
        for data in [
            START + b"\x67sps",
            START + b"\x68pps",
            START + b"\x65idr",
        ]:
            processor.media_message_sink(
                {
                    "header": SimpleNamespace(packet_type=0xA0),
                    "payload": _cpacket(data),
                }
            )

    def encode(frame, *, timeout, square_pixels):
        assert square_pixels is True
        connector.connect.return_value.__exit__.assert_called_once()
        assert frame == ANNEXB and timeout == 7
        return JPEG

    monkeypatch.setattr(live.PreviewPacketProcessor, "process_packet", process)
    monkeypatch.setattr(live, "render_h264_jpeg", encode)
    assert camera.snapshot_bytes(timeout_seconds=7, square_pixels=True) == JPEG
    connector.connect.assert_called_once_with()
    preview.start_live_preview.assert_called_once_with()
    assert packets.call_args.kwargs["duration"] == 7
    assert not list(tmp_path.iterdir())


def test_square_pixels_requires_bool_before_opening_or_waiting(
    stream, tmp_path
):
    camera = camera_for(1, tmp_path)
    camera.connector = Mock()
    for source in (camera, stream):
        for method in (source.snapshot, source.snapshot_bytes):
            for value in ("false", 1, None):
                with pytest.raises(ValueError, match="square_pixels"):
                    method(square_pixels=value)
    with pytest.raises(ValueError, match="suffix"):
        camera.snapshot(output_path="bad.mp4", square_pixels=True)
    camera.connector.connect.assert_not_called()
    assert stream.ready and not list(tmp_path.iterdir())


@pytest.mark.parametrize(
    "frame",
    [
        ANNEXB,
        START
        + bytes.fromhex("6742c01eda0280f6c044000003000400000300a03c58ba80"),
    ],
)
def test_unknown_or_square_sar_does_not_insert_scale(monkeypatch, frame):
    run = Mock(return_value=SimpleNamespace(stdout=JPEG))
    monkeypatch.setattr(ffmpeg.subprocess, "run", run)
    assert (
        ffmpeg.render_h264_jpeg(frame, timeout=1, square_pixels=True) == JPEG
    )
    run.assert_called_once()
    assert "-vf" not in run.call_args.args[0]
