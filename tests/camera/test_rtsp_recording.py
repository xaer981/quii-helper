"""Recording boundaries, cancellation and ownership on a loopback preview."""

import threading
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from quii_helper import (
    CameraCaptureError,
    MediaRenderError,
    QuiiConnectionError,
)
from quii_helper.camera.outputs import recording as output
from quii_helper.camera.streaming import rtsp
from quii_helper.streaming.rtsp import recording
from tests.camera.test_lan_media import ANNEXB, camera_for, local_camera
from tests.media.frames.test_parsing import _cpacket
from tests.protocols.tcp.test_lan_session import media

DELTA = b"\x00\x00\x01\x41delta"
IDR = b"\x00\x00\x01\x65idr"
META = {"frame_stamp": 0x6AA12345, "frame_ms": 0, "fps": 20.0}


@pytest.fixture
def stream(tmp_path):
    with local_camera([media(_cpacket(ANNEXB))]) as (port, _):
        with camera_for(port, tmp_path).serve_rtsp(
            port=0, buffer_seconds=10
        ) as session:
            session.wait_ready(2)
            yield session


def test_history_starts_on_decodable_idr_and_respects_both_windows(
    monkeypatch,
):
    clock = Mock(return_value=100.0)
    monkeypatch.setattr(recording, "time", SimpleNamespace(monotonic=clock))
    recorder = recording.PreviewRecorder(10)

    def publish(at, keyframe):
        clock.return_value = float(at)
        recorder.feed(
            recording.VideoFrame(
                ANNEXB if keyframe else DELTA, keyframe, 20, at, 0
            )
        )

    publish(100, True)
    publish(101, False)
    publish(103, True)
    publish(106, False)
    publish(108, True)
    publish(110, False)
    clock.return_value = 111.0
    clip = recorder.begin(3, 5)
    publish(112, False)
    publish(113, True)
    publish(114, False)
    clip.check()
    assert [frame.stamp for frame in clip.frames] == [108, 110, 112, 113]
    assert [frame.stamp for _, frame in recorder.history] == [
        108,
        110,
        112,
        113,
        114,
    ]
    assert recorder.size == 2 * len(ANNEXB) + 3 * len(DELTA)
    recorder.reset()
    assert not recorder.history and recorder.size == 0


@pytest.mark.parametrize("limit", ["MAX_HISTORY_BYTES", "MAX_HISTORY_FRAMES"])
def test_history_limits_drop_dependents_without_breaking_capture(
    limit, monkeypatch
):
    monkeypatch.setattr(
        recording, limit, len(ANNEXB) if limit.endswith("BYTES") else 1
    )
    recorder = recording.PreviewRecorder(60)
    key = recording.VideoFrame(ANNEXB, True, 20, 1, 0)
    delta = recording.VideoFrame(DELTA, False, 20, 1, 50)
    recorder.feed(key)
    clip = recorder.begin(10, 5)
    recorder.feed(delta)
    assert not recorder.history
    recorder.feed(key)
    assert recorder.size == len(ANNEXB)
    assert clip.frames == [key, delta, key]


def test_live_only_ignores_prior_idr_and_prebuffer_never_returns_stale_video(
    stream, tmp_path
):
    for prebuffer in (0, 10):
        with pytest.raises(CameraCaptureError, match="live video"):
            stream.save_video(0.01, prebuffer_seconds=prebuffer)
    assert not list(tmp_path.iterdir())
    assert stream.ready


@pytest.mark.parametrize("limit", ["MAX_CLIP_BYTES", "MAX_CLIP_FRAMES"])
def test_clip_overflow_interrupts_only_recorder(
    stream, tmp_path, monkeypatch, limit
):
    monkeypatch.setattr(recording, limit, 0)
    with pytest.raises(CameraCaptureError, match="buffer full"):
        stream.save_video(10, prebuffer_seconds=10)
    assert stream.ready and stream.server._recorder.active is None
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize("action", ["close", "suspend"])
def test_recording_is_exclusive_and_disconnect_clears_history(
    stream, monkeypatch, tmp_path, action
):
    waiting = threading.Event()
    wait = recording.Clip.wait

    def signal(clip):
        waiting.set()
        wait(clip)

    monkeypatch.setattr(recording.Clip, "wait", signal)
    server = stream.server
    with ThreadPoolExecutor(max_workers=1) as pool:
        result = pool.submit(stream.save_video, 10, prebuffer_seconds=5)
        assert waiting.wait(2)
        server.publish_frame(DELTA, META)
        with pytest.raises(RuntimeError, match="already in progress"):
            stream.save_video(1)
        if action == "close":
            stream.close()
        else:
            server.suspend_media()
        with pytest.raises(QuiiConnectionError, match="interrupted"):
            result.result(timeout=2)
    assert not server._recorder.history and server._recorder.active is None
    assert not list(tmp_path.iterdir())
    with pytest.raises(QuiiConnectionError, match="active preview"):
        stream.save_video(1)
    if action == "suspend":
        server.resume_media()
        server.publish_frame(IDR, META)
        assert not server._recorder.history
        server.publish_frame(ANNEXB.replace(b"sps", b"new-sps"), META)
        assert len(server._recorder.history) == 1
        assert b"new-sps" in server._recorder.history[0][1].data


def test_render_does_not_block_publisher_and_clip_keeps_its_own_frames(
    stream, tmp_path, monkeypatch
):
    rendering, release = threading.Event(), threading.Event()
    server = stream.server
    target = tmp_path / "visitor.mp4"
    target.write_bytes(b"old")

    def render(raw, video, analysis, **kwargs):
        assert raw.read_bytes() == ANNEXB + DELTA
        assert kwargs["input_fps"] == 25
        assert kwargs["duration_seconds"] == pytest.approx(2 / 25)
        video.write_bytes(b"new")
        rendering.set()
        assert release.wait(3)
        return True, "", ""

    monkeypatch.setattr(output, "write_h264_mp4_if_decodable", render)
    monkeypatch.setattr(
        recording.Clip, "wait", lambda _: server.publish_frame(DELTA, META)
    )
    with ThreadPoolExecutor(max_workers=1) as pool:
        result = pool.submit(
            stream.save_video, 10, prebuffer_seconds=10, output_path=target
        )
        try:
            assert rendering.wait(2)
            assert target.read_bytes() == b"old"
            sequence = server.sequence_number
            server.publish_frame(IDR, META)
            assert sequence != server.sequence_number
            with pytest.raises(RuntimeError, match="already in progress"):
                stream.save_video(1)
        finally:
            release.set()
        assert result.result(timeout=2) == target
    assert target.read_bytes() == b"new"
    assert list(tmp_path.iterdir()) == [target]


def test_failed_render_leaves_no_files_and_preserves_old_target(
    stream, tmp_path, monkeypatch
):
    target = tmp_path / "clip.mp4"
    target.write_bytes(b"previous")
    monkeypatch.setattr(
        recording.Clip,
        "wait",
        lambda _: stream.server.publish_frame(IDR, META),
    )
    monkeypatch.setattr(
        output,
        "write_h264_mp4_if_decodable",
        Mock(return_value=(False, "bad input", "")),
    )
    for path in (None, target.with_suffix("")):
        with pytest.raises(MediaRenderError, match="bad input"):
            stream.save_video(10, output_path=path)
        assert list(tmp_path.iterdir()) == [target]
        assert target.read_bytes() == b"previous"
        assert stream.ready


def test_validation_precedes_connection_and_recording(
    stream, tmp_path, monkeypatch
):
    camera = camera_for(1, tmp_path)
    monkeypatch.setattr(
        rtsp.CameraRtspStream, "start", Mock(side_effect=AssertionError)
    )
    for invalid in (-1, float("inf"), float("nan"), True, None, "1"):
        with pytest.raises(ValueError, match="buffer_seconds"):
            camera.serve_rtsp(buffer_seconds=invalid)
        with pytest.raises(ValueError, match="duration_seconds"):
            stream.save_video(invalid)
        with pytest.raises(ValueError, match="prebuffer_seconds"):
            stream.save_video(1, prebuffer_seconds=invalid)
        with pytest.raises(ValueError, match="timeout_seconds"):
            stream.wait_ready(invalid)
    with pytest.raises(ValueError, match="prebuffer_seconds"):
        stream.save_video(1, prebuffer_seconds=11)
    with pytest.raises(ValueError, match="duration_seconds"):
        stream.save_video(0)
    with pytest.raises(ValueError, match="suffix"):
        stream.save_video(1, output_path=tmp_path / "clip.jpg")
    monkeypatch.setattr(stream, "_thread", threading.current_thread())
    with pytest.raises(RuntimeError, match="producer"):
        stream.save_video(1)
    with pytest.raises(RuntimeError, match="producer"):
        stream.wait_ready()


def test_wait_ready_timeout_keeps_stream_alive_and_propagates_failures(
    tmp_path,
):
    release = threading.Event()
    with local_camera([media(_cpacket(ANNEXB))], before_media=release) as (
        port,
        _,
    ):
        with camera_for(port, tmp_path).serve_rtsp(port=0) as session:
            try:
                with pytest.raises(TimeoutError, match="readiness"):
                    session.wait_ready(0.01)
            finally:
                release.set()
            session.wait_ready(2)
            assert session.ready
        with pytest.raises(QuiiConnectionError, match="not running"):
            session.wait_ready()
    with local_camera([], setup_status=1) as (port, _):
        with camera_for(port, tmp_path).serve_rtsp(port=0) as session:
            with pytest.raises(QuiiConnectionError, match="rejected"):
                session.wait_ready(2)
