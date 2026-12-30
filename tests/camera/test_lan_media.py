"""Exercise Camera against synthetic loopback QUII, never the vendor network."""

import json
import shutil
import socket
import struct
import subprocess
import threading
import time
from contextlib import contextmanager
from unittest.mock import Mock

import pytest

from quii_helper import Camera, CameraCaptureError, QuiiConnectionError
from quii_helper.camera.runtime import lan_capture
from quii_helper.cli.probe import run_probe
from quii_helper.protocols.tcp.codec.message_codec import decode_tcp_header
from quii_helper.streaming.rtp.h264 import annexb_nal_units
from quii_helper.streaming.rtsp.recording import Clip
from tests.media.audio.test_frames import audio_cpacket
from tests.media.frames.test_parsing import _cpacket
from tests.protocols.tcp.test_lan_session import (
    KEY,
    command,
    config,
    media,
    setup_reply,
)
from tests.streaming.test_rtsp_server import _recv_until, _rtsp_request

ANNEXB = (
    b"\x00\x00\x00\x01\x67sps"
    b"\x00\x00\x00\x01\x68pps"
    b"\x00\x00\x00\x01\x65idr"
)


def _read_exact(sock, size):
    result = bytearray()
    while len(result) < size:
        part = sock.recv(size - len(result))
        if not part:
            raise EOFError
        result.extend(part)
    return bytes(result)


@contextmanager
def local_camera(
    packets,
    *,
    setup_status=0,
    play_status=0,
    disconnect=False,
    before_media=None,
):
    stop, closed = threading.Event(), threading.Event()
    errors = []
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        listener.listen()
        listener.settimeout(2)

        def run():
            try:
                with listener.accept()[0] as sock:
                    sock.settimeout(2)
                    _read_exact(sock, 32)
                    sock.sendall(setup_reply(status=setup_status))
                    if setup_status:
                        return
                    play = decode_tcp_header(
                        _read_exact(sock, 32), crypto_mode=2, key=KEY
                    )
                    assert play.header.packet_type == 1
                    _read_exact(sock, play.read_size)
                    sock.sendall(command(status=play_status))
                    if play_status:
                        return
                    if before_media is not None:
                        assert before_media.wait(2)
                    sock.sendall(b"".join(packets))
                    if not disconnect:
                        while not stop.is_set():
                            try:
                                if not sock.recv(4096):
                                    closed.set()
                                    return
                            except TimeoutError:
                                continue
            except (
                EOFError,
                ConnectionResetError,
                ConnectionAbortedError,
                BrokenPipeError,
            ):
                closed.set()
            except Exception as exc:
                errors.append(exc)

        thread = threading.Thread(target=run, daemon=True)
        thread.start()
        try:
            yield listener.getsockname()[1], closed
        finally:
            stop.set()
            thread.join(3)
            assert not thread.is_alive()
            assert not errors


def test_local_camera_accepts_windows_connection_abort(monkeypatch):
    monkeypatch.setattr(
        "tests.camera.test_lan_media._read_exact",
        Mock(side_effect=ConnectionAbortedError(10053, "connection aborted")),
    )
    with local_camera([]) as (port, closed):
        with socket.create_connection(("127.0.0.1", port)):
            assert closed.wait(2)


def test_local_camera_reports_unexpected_socket_errors(monkeypatch):
    failed = threading.Event()

    def invalid_read(sock, size):
        failed.set()
        raise OSError(10022, "invalid socket argument")

    monkeypatch.setattr(
        "tests.camera.test_lan_media._read_exact", invalid_read
    )
    with pytest.raises(AssertionError):
        with local_camera([]) as (port, _):
            with socket.create_connection(("127.0.0.1", port)):
                assert failed.wait(2)


@pytest.fixture(autouse=True)
def no_cloud_or_door(monkeypatch):
    fail = Mock(side_effect=AssertionError("cloud/door call forbidden"))
    monkeypatch.setattr(
        "quii_helper.camera.connection.session.fetch_runtime_credentials", fail
    )
    monkeypatch.setattr("quii_helper.camera.api.request_open_door", fail)
    yield fail
    fail.assert_not_called()


def camera_for(port, tmp_path, **kwargs):
    return Camera(config=config(stream_port=port), data_dir=tmp_path, **kwargs)


def fake_renderer(monkeypatch):
    render = Mock(
        return_value={
            "written": True,
            "snapshot": True,
            "snapshot_path": "image.jpg",
            "mp4": True,
            "mp4_path": "video.mp4",
        }
    )
    monkeypatch.setattr(lan_capture, "write_assembled_h264_stream", render)
    return render


def test_snapshot_assembles_fragments_and_skips_frames_before_keyframe(
    tmp_path, monkeypatch
):
    render = fake_renderer(monkeypatch)
    frame = _cpacket(ANNEXB, fps_raw=80)
    packets = [
        media(_cpacket(b"\x00\x00\x01\x41p", frame_tag=0xE0)),
        media(frame[:8]),
        media(frame[8:23]),
        media(frame[23:]),
    ]
    with local_camera(packets) as (port, closed):
        camera = camera_for(port, tmp_path)
        assert camera.snapshot(timeout_seconds=0.2).name == "image.jpg"
        assert closed.wait(2)
    assembled = render.call_args.args[1]
    assert assembled.stream_bytes == ANNEXB
    assert len(assembled.frames) == 1
    assert render.call_args.kwargs["input_fps"] == 20
    assert render.call_args.kwargs["render_video"] is False
    assert not list(
        tmp_path.iterdir()
    )  # Unused timestamp reservation removed.


@pytest.mark.parametrize("method", ["save_video", "record"])
def test_video_waits_full_window_and_does_not_stretch_sparse_frames(
    tmp_path, monkeypatch, method
):
    render = fake_renderer(monkeypatch)
    with local_camera([media(_cpacket(ANNEXB, fps_raw=80))]) as (port, _):
        camera = camera_for(port, tmp_path)
        start = time.monotonic()
        assert getattr(camera, method)(0.12).name == "video.mp4"
        assert time.monotonic() - start >= 0.12
    assert render.call_args.kwargs["input_fps"] == 20
    assert "target_duration_seconds" not in render.call_args.kwargs
    assert len(render.call_args.args[1].frames) == 1


def test_empty_capture_has_no_artifacts_and_snapshot_reports_failure(tmp_path):
    with local_camera([]) as (port, _):
        result = camera_for(port, tmp_path).capture(duration_seconds=0.03)
        assert result.summary["media_collection"]["media_frame_count"] == 0
        assert result.summary["media_result"] is None
    with local_camera([]) as (port, _):
        with pytest.raises(CameraCaptureError, match="not produced"):
            camera_for(port, tmp_path).snapshot(timeout_seconds=0.03)
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize("method", ["snapshot", "save_video", "serve_rtsp"])
def test_rejected_setup_never_falls_back_to_cloud(tmp_path, method):
    with local_camera([], setup_status=1) as (port, _):
        camera = camera_for(port, tmp_path)
        with pytest.raises(QuiiConnectionError, match="setup was rejected"):
            if method == "serve_rtsp":
                with camera.serve_rtsp(port=0) as stream:
                    stream.wait(timeout=2)
            elif method == "snapshot":
                camera.snapshot(timeout_seconds=0.05)
            else:
                camera.save_video(0.05)


def test_capture_memory_limit_fails_without_partial_success_or_artifacts(
    tmp_path, monkeypatch
):
    monkeypatch.setattr(lan_capture, "MAX_LAN_CAPTURE_BYTES", len(ANNEXB))
    render = fake_renderer(monkeypatch)
    with local_camera([media(_cpacket(ANNEXB) * 2)]) as (port, _):
        with pytest.raises(CameraCaptureError, match="buffer limit"):
            camera_for(port, tmp_path).save_video(0.05)
    render.assert_not_called()
    assert not list(tmp_path.iterdir())


def test_rtsp_publishes_only_after_keyframe_and_close_unblocks_tcp(tmp_path):
    statuses = []
    ready = threading.Event()

    def status(message):
        statuses.append(message)
        if message.startswith("RTSP stream ready:"):
            ready.set()

    frame = _cpacket(ANNEXB)
    with local_camera(
        [
            media(_cpacket(b"\x00\x00\x01\x41p", frame_tag=0xE0)),
            media(frame[:9]),
            media(frame[9:]),
        ]
    ) as (port, closed):
        camera = camera_for(port, tmp_path, status=status)
        with camera.serve_rtsp(port=0) as stream:
            assert ready.wait(2)
            assert stream.assembler.access_unit_count == 1
            assert stream.stats["h264"]["frames"] == 1
            # Input counts the P-frame before the gate and the split IDR once.
            assert stream.stats["source"]["video"]["frames"] == 2
            assert stream.stats["lifetime"]["video_frames"] == 2
            worker = stream._thread
        assert not worker.is_alive()
        assert closed.wait(2)
        assert stream._error is None
    assert not any("credentials" in item for item in statuses)
    assert sum(item.startswith("RTSP stream ready:") for item in statuses) == 1
    assert not list(tmp_path.iterdir())


def test_rtsp_eof_stops_listener_and_wait_reports_error(tmp_path):
    with local_camera([], disconnect=True) as (port, _):
        with camera_for(port, tmp_path).serve_rtsp(port=0) as stream:
            with pytest.raises(QuiiConnectionError, match="receive failed"):
                stream.wait(timeout=2)
            assert not stream.server._running


def _play_video(viewer, stream):
    viewer.sendall(
        _rtsp_request(
            "SETUP",
            stream.url + "/trackID=0",
            1,
            {"Transport": "RTP/AVP/TCP;unicast;interleaved=0-1"},
        )
    )
    assert b"200 OK" in _recv_until(viewer, b"\r\n\r\n")
    viewer.sendall(_rtsp_request("PLAY", stream.url, 2))
    assert b"200 OK" in _recv_until(viewer, b"\r\n\r\n")


def test_lan_tcp_to_rtsp_client_receives_rtp(tmp_path):
    release = threading.Event()
    with local_camera([media(_cpacket(ANNEXB))], before_media=release) as (
        port,
        _,
    ):
        with camera_for(port, tmp_path).serve_rtsp(port=0) as stream:
            try:
                with socket.create_connection(
                    ("127.0.0.1", stream.server.port), timeout=2
                ) as viewer:
                    _play_video(viewer, stream)
                    release.set()
                    header = _read_exact(viewer, 4)
                    assert header[:2] == b"$\x00"
                    packet = _read_exact(
                        viewer, int.from_bytes(header[2:], "big")
                    )
                    assert packet[12:] == b"\x67sps"
            finally:
                release.set()


def test_rtsp_close_during_lan_setup_prevents_play(tmp_path, monkeypatch):
    camera = camera_for(34567, tmp_path)
    entered, released = threading.Event(), threading.Event()
    session = camera.connector.create_lan_session()
    play = Mock(side_effect=AssertionError("play after close"))
    monkeypatch.setattr(session._client, "send_live_open", play)
    monkeypatch.setattr(session._client, "connect", lambda **kw: None)
    monkeypatch.setattr(session._client, "send_setup", lambda: None)

    def setup():
        entered.set()
        assert released.wait(2)
        return {"raw": setup_reply(), "status": 0, "crypto_mode": 2}

    monkeypatch.setattr(session._client, "recv_setup", setup)
    monkeypatch.setattr(
        camera.connector, "create_lan_session", lambda: session
    )
    monkeypatch.setattr(
        "quii_helper.camera.streaming.rtsp.PRODUCER_JOIN_TIMEOUT_SECONDS", 0.01
    )
    stream = camera.serve_rtsp(port=0)
    try:
        assert entered.wait(2)
        worker = stream._thread
        stream.close()
        assert session._closed.is_set()
        with pytest.raises(RuntimeError, match="still stopping"):
            stream.start()
    finally:
        released.set()
        stream.wait(timeout=2)
        stream.close()
    assert not worker.is_alive()
    assert stream._error is None
    play.assert_not_called()


@pytest.fixture
def encoded_frame():
    return _encode_color_frame("64x48")


def _encode_color_frame(size, sar="1/1"):
    if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
        pytest.skip("FFmpeg/ffprobe required for real rendering regression")
    return subprocess.run(
        [
            "ffmpeg",
            "-loglevel",
            "error",
            "-f",
            "lavfi",
            "-i",
            f"color=c=green:size={size}:rate=20,setsar={sar}",
            "-frames:v",
            "1",
            "-c:v",
            "libx264",
            "-preset",
            "ultrafast",
            "-tune",
            "zerolatency",
            "-f",
            "h264",
            "pipe:1",
        ],
        check=True,
        capture_output=True,
        timeout=10,
    ).stdout


def when_snapshot_requested(stream, callback, monkeypatch):
    register = stream.server.snapshot_request

    @contextmanager
    def request():
        with register() as pending:
            callback()
            yield pending

    monkeypatch.setattr(stream.server, "snapshot_request", request)


def _jpeg_size(jpeg):
    return subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "stream=codec_name,width,height,sample_aspect_ratio,display_aspect_ratio",
            "-of",
            "csv=p=0",
            "pipe:0",
        ],
        input=jpeg,
        check=True,
        capture_output=True,
        timeout=10,
    ).stdout.strip()


@pytest.mark.parametrize("file", [False, True])
def test_standalone_square_pixels_from_one_preview(tmp_path, file):
    frame = _encode_color_frame("960x1080", "2/1")
    packet = media(_cpacket(frame, height=1080))
    with local_camera([packet]) as (port, closed):
        camera = camera_for(port, tmp_path)
        if file:
            path = camera.snapshot(
                square_pixels=True, output_path=tmp_path / "door"
            )
            assert path == tmp_path / "door.jpg"
            jpeg = path.read_bytes()
        else:
            jpeg = camera.snapshot_bytes(square_pixels=True)
        assert closed.wait(2)
    assert _jpeg_size(jpeg) == b"mjpeg,1920,1080,1:1,16:9"
    assert list(tmp_path.iterdir()) == (
        [tmp_path / "door.jpg"] if file else []
    )


def test_mixed_annexb_prefixes_preserve_geometry_for_probe_and_snapshot(
    tmp_path, capsys
):
    units = annexb_nal_units(_encode_color_frame("960x1080", "2/1"))
    assert units[0][0] & 31 == 7
    frame = b"\x00\x00\x01" + b"\x00\x00\x00\x01".join(units)
    packet = _cpacket(frame, height=1080)
    packets = [media(packet[:22]), media(packet[22:])]
    with local_camera(packets) as (port, _):
        assert run_probe(config(stream_port=port), 1, json_output=True) == 0
    video = json.loads(capsys.readouterr().out)["video"]
    assert video["sample_aspect_ratio"] == "2:1"
    with local_camera(packets) as (port, _):
        jpeg = camera_for(port, tmp_path).snapshot_bytes(
            timeout_seconds=2, square_pixels=True
        )
    assert _jpeg_size(jpeg) == b"mjpeg,1920,1080,1:1,16:9"


def test_session_square_pixels_is_per_snapshot_not_per_preview(
    tmp_path, monkeypatch
):
    frame = _encode_color_frame("960x1080", "2/1")
    packet = media(_cpacket(frame, height=1080))
    with local_camera([packet]) as (port, closed):
        camera = camera_for(port, tmp_path)
        connect = Mock(wraps=camera.connector.create_lan_session)
        monkeypatch.setattr(camera.connector, "create_lan_session", connect)
        with camera.serve_rtsp(port=0) as session:
            session.wait_ready(timeout_seconds=2)
            when_snapshot_requested(
                session, lambda: session.server.publish(frame), monkeypatch
            )
            path = session.snapshot(square_pixels=True)
            corrected = session.snapshot_bytes(square_pixels=True)
            original = session.snapshot_bytes()
            assert session.ready and not closed.is_set()
            connect.assert_called_once_with()
        assert closed.wait(2)
    assert _jpeg_size(path.read_bytes()) == b"mjpeg,1920,1080,1:1,16:9"
    assert _jpeg_size(corrected) == b"mjpeg,1920,1080,1:1,16:9"
    assert _jpeg_size(original).startswith(b"mjpeg,960,1080,")


def test_square_pixels_preserves_real_four_by_three(tmp_path):
    frame = _encode_color_frame("640x480")
    with local_camera([media(_cpacket(frame, width=640, height=480))]) as (
        port,
        _,
    ):
        jpeg = camera_for(port, tmp_path).snapshot_bytes(square_pixels=True)
    assert _jpeg_size(jpeg) == b"mjpeg,640,480,1:1,4:3"


@pytest.mark.parametrize("audio", [False, True])
def test_rtsp_snapshot_uses_the_same_lan_preview_as_viewer(
    tmp_path, encoded_frame, audio, monkeypatch
):
    release = threading.Event()
    video = _cpacket(
        encoded_frame, frame_stamp=0x6AA12345, width=64, height=48
    )
    packets = [media(video)]
    if audio:
        packets.insert(0, media(audio_cpacket()))
    with local_camera(packets, before_media=release) as (port, closed):
        camera = camera_for(port, tmp_path)
        connect = Mock(wraps=camera.connector.create_lan_session)
        monkeypatch.setattr(camera.connector, "create_lan_session", connect)
        with camera.serve_rtsp(port=0, audio=audio) as stream:
            when_snapshot_requested(stream, release.set, monkeypatch)
            with socket.create_connection(
                ("127.0.0.1", stream.server.port), timeout=2
            ) as viewer:
                _play_video(viewer, stream)
                jpeg = stream.snapshot_bytes()
                assert _read_exact(viewer, 2) == b"$\x00"
                assert stream.ready and stream.server.client_count == 1
                stats = stream.stats
                assert stats["rtsp_clients"] == 1
                assert stats["source"]["audio"]["frames"] == int(audio)
                assert stats["h264"]["audio_frames"] == int(audio)
                assert stats["source"]["video"]["width"] == 64
                assert not closed.is_set()
                connect.assert_called_once_with()
        assert closed.wait(2)
    assert not list(tmp_path.iterdir())
    probe = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "stream=codec_name,width,height",
            "-of",
            "csv=p=0",
            "pipe:0",
        ],
        input=jpeg,
        capture_output=True,
        check=True,
        timeout=10,
    )
    assert probe.stdout.strip() == b"mjpeg,64,48"


def test_automatic_raw_capture_keeps_timestamp_without_reservation(tmp_path):
    frame = _cpacket(ANNEXB, fps_raw=80, width=64, height=48)
    with local_camera([media(frame)]) as (port, _):
        result = camera_for(port, tmp_path).capture(
            duration_seconds=0.1, render_snapshot=False, render_video=False
        )
    (raw,) = tmp_path.glob("??-??-????_??-??-??.h264")
    assert str(raw) == result.summary["media_result"]["stream_path"]
    assert raw.read_bytes() == ANNEXB
    assert list(tmp_path.iterdir()) == [raw]


def test_snapshot_bytes_receives_fragments_without_files_or_rtsp(
    tmp_path, encoded_frame, monkeypatch
):
    frame = _cpacket(encoded_frame, width=64, height=48)
    with local_camera([media(frame[:8]), media(frame[8:])]) as (port, closed):
        camera = camera_for(port, tmp_path)
        monkeypatch.setattr(
            socket.socket, "bind", Mock(side_effect=AssertionError)
        )
        jpeg = camera.snapshot_bytes()
        assert closed.wait(2)
    assert not list(tmp_path.iterdir())
    assert (
        subprocess.run(
            [
                "ffprobe",
                "-v",
                "error",
                "-show_entries",
                "stream=codec_name,width,height",
                "-of",
                "csv=p=0",
                "pipe:0",
            ],
            input=jpeg,
            check=True,
            capture_output=True,
            timeout=10,
        ).stdout.strip()
        == b"mjpeg,64,48"
    )


def test_snapshot_bytes_rejects_bad_timeouts_or_missing_idr(tmp_path):
    with local_camera([]) as (port, closed):
        camera = camera_for(port, tmp_path)
        for timeout in (True, 0, -1, float("inf"), float("nan"), None):
            with pytest.raises(ValueError, match="timeout_seconds"):
                camera.snapshot_bytes(timeout_seconds=timeout)
        with pytest.raises(CameraCaptureError, match="keyframe"):
            camera.snapshot_bytes(timeout_seconds=0.03)
        assert closed.wait(2)
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize("audio,channels", [(False, 1), (True, 1), (True, 0)])
def test_mp4_uses_one_preview_and_keeps_playing_to_rtsp_viewer(
    tmp_path, monkeypatch, encoded_frame, audio, channels
):
    release = threading.Event()
    video = _cpacket(
        encoded_frame, fps_raw=80, width=64, height=48, frame_stamp=0x6AA12345
    )
    sound = audio_cpacket(
        (b"\xaa" * 4 + b"\x2a" * 4) * 40, ms=0, channels=channels
    )
    packets = [media(video + sound) for _ in range(20)]
    with local_camera(packets, before_media=release) as (port, closed):
        camera = camera_for(port, tmp_path)
        connect = Mock(wraps=camera.connector.create_lan_session)
        monkeypatch.setattr(camera.connector, "create_lan_session", connect)
        with camera.serve_rtsp(port=0, audio=audio) as stream:
            with socket.create_connection(
                ("127.0.0.1", stream.server.port), timeout=3
            ) as viewer:
                _play_video(viewer, stream)

                def collect(clip):
                    release.set()
                    assert _read_exact(viewer, 2) == b"$\x00"
                    stream.wait_ready(3)
                    deadline = time.monotonic() + 3
                    while len(clip.frames) < (40 if audio else 20):
                        assert time.monotonic() < deadline
                        time.sleep(0.01)

                # End the test window when all packets arrive, independent of CI speed.
                monkeypatch.setattr(Clip, "wait", collect)
                path = stream.save_video(10)
                connect.assert_called_once_with()
                assert stream.ready and stream.server.client_count == 1
                assert not closed.is_set()
                assert not stream.server._recorder.history
        assert closed.wait(2)
    assert list(tmp_path.iterdir()) == [path]
    tracks = json.loads(
        subprocess.check_output(
            [
                "ffprobe",
                "-v",
                "error",
                "-show_streams",
                "-of",
                "json",
                str(path),
            ],
            timeout=10,
        )
    )["streams"]
    assert [t["codec_name"] for t in tracks] == (
        ["h264", "aac"] if audio else ["h264"]
    )
    assert tracks[0]["nb_frames"] == "20"
    assert tracks[0]["r_frame_rate"] == "20/1"
    if audio:
        assert tracks[1]["sample_rate"] == "8000"
        assert tracks[1]["channels"] == 1
    subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-xerror",
            "-i",
            str(path),
            "-f",
            "null",
            "-",
        ],
        check=True,
        timeout=10,
    )


@pytest.mark.parametrize("suffix", [".jpg", ".mp4"])
def test_capture_preserves_existing_raw_sibling(
    tmp_path, encoded_frame, suffix, monkeypatch
):
    monkeypatch.chdir(tmp_path)
    original = tmp_path / "hall.h264"
    original.write_bytes(b"existing capture")
    frame = _cpacket(encoded_frame, fps_raw=80, width=64, height=48)
    with local_camera([media(frame * 10)]) as (port, _):
        camera = camera_for(port, tmp_path / "data")
        result = camera.capture(
            duration_seconds=0.25,
            output_path="hall" + suffix,
            render_snapshot=suffix == ".jpg",
            render_video=suffix == ".mp4",
        )
    output = (
        result.require_snapshot()
        if suffix == ".jpg"
        else result.require_video()
    )
    assert output == tmp_path / ("hall" + suffix)
    assert output.stat().st_size
    assert original.read_bytes() == b"existing capture"
    assert list(tmp_path.glob("*.h264")) == [original]


@pytest.mark.parametrize(
    "path,snapshot,video",
    [
        ("clip.txt", True, True),
        ("clip.mp4", True, False),
        ("clip.jpg", False, True),
    ],
)
def test_capture_checks_suffix_before_connecting(
    tmp_path, monkeypatch, path, snapshot, video
):
    camera = camera_for(1, tmp_path)
    monkeypatch.setattr(
        camera, "_capture_summary", lambda **kw: pytest.fail("capture started")
    )
    with pytest.raises(ValueError, match="output_path"):
        camera.capture(
            output_path=path, render_snapshot=snapshot, render_video=video
        )


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="FFmpeg required")
def test_prebuffer_and_live_frames_decode_identically_during_snapshot(
    tmp_path, monkeypatch
):
    def ffmpeg(*args, data=None):
        return subprocess.run(
            ["ffmpeg", "-v", "error", "-xerror", *args, "pipe:1"],
            input=data,
            capture_output=True,
            check=True,
            timeout=10,
        ).stdout

    original = ffmpeg(
        "-f",
        "lavfi",
        "-i",
        "testsrc2=size=64x48:rate=20",
        "-frames:v",
        "12",
        "-c:v",
        "libx264",
        "-preset",
        "ultrafast",
        "-tune",
        "zerolatency",
        "-x264-params",
        "aud=1:keyint=6:scenecut=0",
        "-f",
        "h264",
    )
    units = []
    for nal in annexb_nal_units(original):
        if nal[0] & 31 == 9:
            units.append(b"")
        units[-1] += b"\x00\x00\x00\x01" + nal
    assert len(units) == 12
    frames = [
        _cpacket(
            unit,
            frame_tag=0xE1 if i % 6 == 0 else 0xE0,
            fps_raw=80,
            width=64,
            height=48,
        )
        for i, unit in enumerate(units)
    ]
    history, live, done = (threading.Event() for _ in range(3))
    # Split between two P-frames: the trigger is not a convenient keyframe.
    packets = [media(b"".join(frames[:4])), media(b"".join(frames[4:]))]
    with local_camera(packets) as (port, _):
        camera = camera_for(port, tmp_path)
        source = camera.connector.create_lan_session()
        connect = Mock(return_value=source)
        monkeypatch.setattr(camera.connector, "create_lan_session", connect)
        read = source.recv_message
        received = 0

        def receive(*, timeout):
            nonlocal received
            if received == 1:
                history.set()
                assert live.wait(3)
            elif received == 2:
                done.set()
            message = read(timeout=timeout)
            received += int(message["is_media"])
            return message

        monkeypatch.setattr(source, "recv_message", receive)
        with camera.serve_rtsp(port=0, buffer_seconds=10) as stream:
            assert history.wait(3)
            when_snapshot_requested(stream, live.set, monkeypatch)

            def collect(clip):
                assert len(clip.frames) == 4
                assert stream.snapshot_bytes().startswith(b"\xff\xd8")
                assert done.wait(3)

            monkeypatch.setattr(Clip, "wait", collect)
            path = stream.save_video(
                10, prebuffer_seconds=10, output_path=tmp_path / "event"
            )
            connect.assert_called_once_with()
            assert stream.ready
    assert path == tmp_path / "event.mp4"
    expected = ffmpeg(
        "-f", "h264", "-i", "pipe:0", "-f", "rawvideo", data=original
    )
    assert len(expected) == 12 * 64 * 48 * 3 // 2
    assert ffmpeg("-i", str(path), "-f", "rawvideo") == expected


def test_real_tcp_to_jpeg_and_mp4_preserves_source_fps(
    tmp_path, encoded_frame
):
    frame = _cpacket(encoded_frame, fps_raw=80, width=64, height=48)
    with local_camera([media(frame)]) as (port, _):
        image = camera_for(port, tmp_path).snapshot(timeout_seconds=0.1)
        assert image.read_bytes().startswith(b"\xff\xd8")
    with local_camera([media(frame * 20)]) as (port, _):
        video = camera_for(port, tmp_path).save_video(0.1)
        probe = json.loads(
            subprocess.check_output(
                [
                    "ffprobe",
                    "-v",
                    "error",
                    "-show_streams",
                    "-of",
                    "json",
                    str(video),
                ],
                timeout=10,
            )
        )["streams"][0]
        assert probe["nb_frames"] == "20"
        assert probe["r_frame_rate"] == "20/1"
        assert float(probe["duration"]) == pytest.approx(1.0, abs=0.06)
    assert len(list(tmp_path.glob("*.jpg"))) == 1
    assert len(list(tmp_path.glob("*.mp4"))) == 1
    assert not list(tmp_path.glob("*.h264"))


@pytest.mark.parametrize(
    "codec,method,channels",
    [
        (4, "save_video", 1),
        (5, "record", 1),
        (4, "capture", 1),
        (5, "save_video", 0),
    ],
)
def test_mp4_automatically_muxes_audio_without_shortening_video(
    tmp_path, encoded_frame, codec, method, channels
):
    stamp = 0x6AA12345
    packets = [media(audio_cpacket(b"before-keyframe", codec=codec, ms=0))]
    for index in range(20):
        packet = bytearray(
            _cpacket(
                encoded_frame,
                fps_raw=80,
                width=64,
                height=48,
                frame_stamp=stamp,
            )
        )
        packet[12:14] = (index * 50).to_bytes(2, "little")
        packets.append(media(bytes(packet)))
        if index == 4:
            for audio_index in range(10):
                packets.append(
                    media(
                        audio_cpacket(
                            (b"\xaa" * 4 + b"\x2a" * 4) * 40,
                            codec=codec,
                            channels=channels,
                            ms=200 + audio_index * 40,
                        )
                    )
                )
    with local_camera(packets) as (port, _):
        camera = camera_for(port, tmp_path)
        if method == "capture":
            result = camera.capture(
                duration_seconds=0.15, stop_when_decodable=False
            )
            video = result.require_video()
            assert (
                result.require_snapshot().read_bytes().startswith(b"\xff\xd8")
            )
            assert result.summary["media_result"]["summary"]["audio"][
                "included"
            ]
        else:
            video = getattr(camera, method)(0.15)
    probe = json.loads(
        subprocess.check_output(
            [
                "ffprobe",
                "-v",
                "error",
                "-show_streams",
                "-show_format",
                "-of",
                "json",
                str(video),
            ],
            timeout=10,
        )
    )
    tracks = {item["codec_type"]: item for item in probe["streams"]}
    assert set(tracks) == {"video", "audio"}
    assert tracks["video"]["codec_name"] == "h264"
    assert tracks["video"]["nb_frames"] == "20"
    assert tracks["audio"]["codec_name"] == "aac"
    assert tracks["audio"]["sample_rate"] == "8000"
    assert tracks["audio"]["channels"] == 1
    assert float(probe["format"]["duration"]) == pytest.approx(1.0, abs=0.06)
    assert float(tracks["audio"]["start_time"]) == pytest.approx(0, abs=0.02)
    pcm = subprocess.check_output(
        [
            "ffmpeg",
            "-v",
            "error",
            "-i",
            str(video),
            "-map",
            "0:a:0",
            "-f",
            "s16le",
            "pipe:1",
        ],
        timeout=10,
    )
    samples = struct.unpack(f"<{len(pcm) // 2}h", pcm)
    onset = next(
        index for index, sample in enumerate(samples) if abs(sample) > 512
    )
    assert 0.15 <= onset / 8000 <= 0.23
    subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-xerror",
            "-i",
            str(video),
            "-map",
            "0:v:0",
            "-map",
            "0:a:0",
            "-f",
            "null",
            "-",
        ],
        check=True,
        capture_output=True,
        timeout=10,
    )
    assert all(path.suffix in {".mp4", ".jpg"} for path in tmp_path.iterdir())
    assert len(list(tmp_path.glob("*.mp4"))) == 1


def test_snapshot_does_not_collect_audio(tmp_path, monkeypatch):
    render = fake_renderer(monkeypatch)
    with local_camera(
        [
            media(_cpacket(ANNEXB)),
            media(audio_cpacket()),
        ]
    ) as (port, _):
        camera_for(port, tmp_path).snapshot(timeout_seconds=0.1)
    assert render.call_args.args[1].audio is None


def test_audio_counts_towards_the_shared_capture_memory_limit(
    tmp_path, monkeypatch
):
    monkeypatch.setattr(
        lan_capture, "MAX_LAN_CAPTURE_BYTES", len(ANNEXB) + 319
    )
    render = fake_renderer(monkeypatch)
    with local_camera(
        [
            media(_cpacket(ANNEXB, frame_stamp=0x6AA12345)),
            media(audio_cpacket(b"a" * 320, ms=0)),
        ]
    ) as (port, _):
        with pytest.raises(CameraCaptureError, match="buffer limit"):
            camera_for(port, tmp_path).save_video(0.1)
    render.assert_not_called()


def test_unsupported_audio_warns_but_preserves_video_capture(
    tmp_path, monkeypatch
):
    render = fake_renderer(monkeypatch)
    with local_camera(
        [
            media(_cpacket(ANNEXB, frame_stamp=0x6AA12345)),
            media(audio_cpacket(codec=9)),
        ]
    ) as (port, _):
        with pytest.warns(UserWarning, match="video-only"):
            camera_for(port, tmp_path).save_video(0.1)
    assembled = render.call_args.args[1]
    assert assembled.stream_bytes == ANNEXB
    assert assembled.audio.skipped_reason and not assembled.audio.data
