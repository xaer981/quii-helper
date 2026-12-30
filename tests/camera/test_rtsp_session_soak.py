"""Exercise a LAN Camera session from a loopback QUII peer to RTP readers."""

import gc
import json
import math
import os
import socket
import struct
import threading
import time
import tracemalloc
from contextlib import closing
from itertools import count

from quii_helper.camera.streaming import rtsp
from quii_helper.protocols.tcp.codec.message_codec import decode_tcp_header
from tests.camera.test_lan_media import ANNEXB, _read_exact, camera_for
from tests.media.audio.test_frames import audio_cpacket
from tests.media.frames.test_parsing import _cpacket
from tests.package.test_release_gate import load_script
from tests.protocols.tcp.test_lan_session import (
    KEY,
    command,
    media,
    setup_reply,
)

soak = load_script("check_rtsp_soak")
VIDEO = _cpacket(ANNEXB + b"x" * 4096)
AUDIO = audio_cpacket(b"\xd5" * 320)


def _packet(index, *, audio_only=False):
    # Each source runs for less than a minute. Both tracks share a 40 ms tick.
    seconds, ms = divmod(index * 40, 1000)
    stamp = struct.pack("<IH", soak.STAMP | seconds, ms)
    audio = AUDIO[:8] + stamp + AUDIO[14:]
    video = b"" if audio_only else VIDEO[:8] + stamp + VIDEO[14:]
    return media(video + audio)


def _start_source(peer, session):
    peer.settimeout(3)
    _read_exact(peer, 32)
    peer.sendall(setup_reply())
    play = decode_tcp_header(_read_exact(peer, 32), crypto_mode=2, key=KEY)
    assert play.header.packet_type == 1
    _read_exact(peer, play.read_size)
    peer.sendall(command() + _packet(0))
    session.wait_ready(timeout_seconds=3)


def _until(predicate, reason):
    deadline = time.monotonic() + 3
    while not predicate():
        assert time.monotonic() < deadline, reason
        time.sleep(0.01)


def _received(viewer, frames):
    assert viewer.error is None, repr(viewer.error)
    return viewer.frames == viewer.audio_packets == frames


def _play(peer, session, viewer, end):
    """Keep the first viewer playing while a second joins and leaves."""
    with closing(soak.Viewer(session.server)) as other:
        assert session.stats["rtsp_clients"] == 2
        peer.sendall(_packet(1))
        _until(lambda: _received(other, 1), "second viewer missed A/V")
        _until(lambda: _received(viewer, 1), "first viewer missed A/V")
        workers = [
            thread
            for client in session.server._playing_clients()
            for thread in (client._thread, client._sender_thread)
        ]
        assert len(workers) == 4
    _until(lambda: session.stats["rtsp_clients"] == 1, "viewer retained")
    frames = 1
    while True:
        frames += 1
        peer.sendall(_packet(frames))
        assert viewer.error is None, repr(viewer.error)
        if time.monotonic() >= end:
            break
        time.sleep(0.04)
    _until(lambda: _received(viewer, frames), "incomplete A/V delivery")
    return frames + 1, workers  # Includes the initial pair before PLAY.


def _stall_video(peer, session, viewer, retrying, initial):
    """Keep sending G.711 up to the video timeout, including during the gap."""
    start = time.monotonic()
    index = initial
    before = viewer.audio_packets
    last_audio = start
    saw_gap = False
    while not retrying.wait(0.04):
        elapsed = time.monotonic() - start
        assert elapsed < rtsp.LAN_VIDEO_STALL_SECONDS + 4
        if viewer.audio_packets > before:
            last_audio = time.monotonic()
            before = viewer.audio_packets
        source = session.stats["source"]
        # The reported age can round up to 1.000 before a full second passes.
        if elapsed >= 1 and source and source["audio"]["frames"] > initial:
            assert source["video"]["last_frame_age_seconds"] >= 1
            assert source["video"]["gaps"] >= 1
            assert source["video"]["frames"] == initial
            saw_gap = True
        try:
            peer.sendall(_packet(index, audio_only=True))
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            break
        index += 1
    assert retrying.wait(3), "audio masked video loss"
    assert saw_gap, "live statistics missed the video stall"
    assert (
        last_audio - start >= rtsp.LAN_VIDEO_STALL_SECONDS * 0.7
    ), "audio stopped early"
    assert viewer.frames == initial - 1


def _worker_names():
    return sorted(
        t.name
        for t in threading.enumerate()
        if t.name.startswith(("quii-", "release-gate-viewer"))
    )


def _descriptors():
    if os.name == "nt":
        import ctypes

        handles = ctypes.c_ulong()
        if not ctypes.windll.kernel32.GetProcessHandleCount(
            ctypes.c_void_p(-1), ctypes.byref(handles)
        ):
            raise ctypes.WinError()
        return handles.value
    if os.path.isdir("/proc/self/fd"):
        return len(os.listdir("/proc/self/fd"))
    return None


def _check_counts(session, recovery, previous, pairs):
    stats = session.stats
    totals = stats["lifetime"]
    assert totals["reconnect_attempts"] == recovery
    assert totals["reconnects"] == recovery
    for track in ("video", "audio"):
        key = f"{track}_frames"
        assert stats["source"][track]["frames"] == pairs
        assert totals[key] == previous[key] + pairs


def _exercise(session, listener, retrying, paused, seconds):
    """Exceed the three-retry budget by restoring stable video between faults."""
    url = session.url
    deadline = time.monotonic() + seconds
    previous = {"video_frames": 0, "audio_frames": 0}
    baseline = None
    growth = 0
    window = 32 if seconds >= 120 else 0.4
    for recovery in count():
        with listener.accept()[0] as peer:
            retrying.clear()
            _start_source(peer, session)
            assert session.url == url
            _until(
                lambda: session.stats["lifetime"]["reconnects"] == recovery,
                "recovery not counted",
            )
            _check_counts(session, recovery, previous, 1)
            with closing(soak.Viewer(session.server)) as viewer:
                duration = window if recovery else min(window, 1)
                end = min(deadline, time.monotonic() + duration)
                frames, workers = _play(peer, session, viewer, end)
                _check_counts(session, recovery, previous, frames)
                # Sample the live assembler before a disconnect resets it.
                gc.collect()
                retained = tracemalloc.get_traced_memory()[0]
                if baseline is None:
                    baseline = retained
                growth = max(growth, retained - baseline)
                assert growth <= 8 * 1024 * 1024, "retained Python memory grew"
                if recovery == 2:
                    _stall_video(peer, session, viewer, retrying, frames)
                else:
                    peer.shutdown(socket.SHUT_WR)
                assert retrying.wait(3), "source loss not detected"
                assert paused["source"] is None
                assert paused["rtsp_clients"] == 0
                totals = paused["lifetime"]
                assert (
                    totals["video_frames"] == previous["video_frames"] + frames
                )
                extra = (
                    totals["audio_frames"] - previous["audio_frames"] - frames
                )
                if recovery == 2:
                    assert extra > 0
                else:
                    assert extra == 0
                previous = totals
                viewer.thread.join(2)
                assert not viewer.thread.is_alive()
                assert isinstance(
                    viewer.error,
                    (EOFError, ConnectionResetError, ConnectionAbortedError),
                ), repr(viewer.error)
                # PyTracer retains stopped threads and their Windows handles.
                _until(
                    lambda: not any(t.is_alive() for t in workers),
                    "RTSP client workers survived disconnect",
                )
        if recovery >= 4 and time.monotonic() >= deadline:
            # Cancel during backoff, before a further attempt can begin.
            session.close()
            session.wait(0)
            frozen = session.stats["lifetime"]
            assert (
                frozen["reconnect_attempts"]
                == frozen["reconnects"]
                == recovery
            )
            assert frozen["video_frames"] == previous["video_frames"]
            assert frozen["audio_frames"] == previous["audio_frames"]
            return growth


def _cancel_partial_read(session, listener, port):
    """Wait for a partial message to reach the TCP reader before cancellation."""
    with session, listener.accept()[0] as peer:
        assert session.server.port == port
        _start_source(peer, session)
        assert session.stats["lifetime"]["reconnect_attempts"] == 0
        assert session.stats["lifetime"]["video_frames"] == 1
        transport = session._packet_stream._client.transport
        peer.sendall(_packet(1)[:-10])
        _until(
            lambda: len(transport._receive_buffer) > 32, "no partial payload"
        )
        session.close()
        session.wait(0)
        assert transport.sock is None
        assert session.stats["lifetime"]["video_frames"] == 1
        assert session.server._sock is None


def _idle_resources(workers):
    _until(lambda: _worker_names() == workers, "RTSP workers leaked")
    gc.collect()
    return _descriptors()


def test_rtsp_session_soak(request, monkeypatch, tmp_path):
    seconds = request.config.getoption("--rtsp-session-seconds")
    assert math.isfinite(seconds) and seconds >= 3
    if seconds < 120:
        # Keep the regular test matrix short. The full wheel soak changes no timers.
        monkeypatch.setattr(rtsp, "LAN_RECONNECT_STABLE_SECONDS", 0.1)
        monkeypatch.setattr(rtsp, "LAN_VIDEO_STALL_SECONDS", 1.5)
        monkeypatch.setattr(rtsp, "LAN_RECONNECT_DELAYS", (0.25, 0.5, 1.0))
    retrying = threading.Event()
    paused = {}

    def status(message):
        # Sample in the producer, before the next attempt can replace the source.
        if message.startswith("LAN RTSP reconnecting"):
            assert not session.ready
            paused.update(session.stats)
            retrying.set()

    workers = _worker_names()
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        listener.listen()
        listener.settimeout(7)
        camera = camera_for(listener.getsockname()[1], tmp_path, status=status)
        session = camera.serve_rtsp(port=0, audio=True, reconnect=True)
        port = session.server.port
        # Compare the same idle objects after warming up TCP, crypto and threads.
        _cancel_partial_read(session, listener, port)
        descriptors = _idle_resources(workers)
        started = time.monotonic()
        already_tracing = tracemalloc.is_tracing()
        if not already_tracing:
            tracemalloc.start()
        try:
            with session:
                growth = _exercise(
                    session, listener, retrying, paused, seconds
                )
        finally:
            if not already_tracing:
                tracemalloc.stop()
        frozen = session.stats["lifetime"]
        assert session.server._sock is None
        _idle_resources(workers)
        assert session.stats["lifetime"] == frozen
        _cancel_partial_read(session, listener, port)
        after = _idle_resources(workers)
        if descriptors is not None:
            assert after <= descriptors, "process descriptor count grew"
    print(
        json.dumps(
            {
                "elapsed_seconds": round(time.monotonic() - started, 3),
                "lifetime": frozen,
                "retained_python_growth_bytes": growth,
                "descriptors_before": descriptors,
                "descriptors_after": after,
                "scope": "synthetic QUII to RTSP/TCP; no decoding or camera",
            }
        )
    )
