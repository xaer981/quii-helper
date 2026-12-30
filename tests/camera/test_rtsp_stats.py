"""Use scripted input and a monotonic clock, not a camera or a real delay."""

import json
import time
from dataclasses import asdict
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from quii_helper import Camera
from quii_helper.camera.runtime import probe
from quii_helper.camera.streaming import rtsp
from quii_helper.preview.pipeline.config import (
    DEFAULT_PREVIEW_CAPTURE_SETTINGS,
)
from tests.camera.test_lan_media import ANNEXB
from tests.media.audio.test_frames import audio_cpacket
from tests.media.frames.test_parsing import _cpacket
from tests.media.h264.test_geometry import ANAMORPHIC
from tests.protocols.tcp.test_lan_session import config


@pytest.fixture
def stream(tmp_path, monkeypatch):
    clock = SimpleNamespace(now=100.0)
    clock.monotonic = lambda: clock.now
    clock.sleep = time.sleep
    monkeypatch.setattr(rtsp, "time", clock)
    handle = rtsp.CameraRtspStream(
        connector=MagicMock(),
        preview_settings=DEFAULT_PREVIEW_CAPTURE_SETTINGS,
        data_dir=tmp_path,
        emit=MagicMock(),
        status=MagicMock(),
        port=0,
        connection_mode="lan",
    )
    yield handle, clock
    handle.close()
    handle.connector.fetch_credentials.assert_not_called()
    handle.connector.create_lan_talk_session.assert_not_called()
    assert not list(tmp_path.iterdir())


def _message(payload):
    return {
        "header": SimpleNamespace(packet_type=0xA0),
        "payload": payload,
        "is_media": True,
    }


def _run(handle, messages):
    session = handle.connector.create_lan_session.return_value
    session.recv_message.side_effect = lambda **_: next(messages)
    handle.start()
    handle._thread.join(2)
    assert not handle._thread.is_alive()
    handle.wait(0)
    handle.close()


def test_reading_live_stats_does_not_change_fps_gaps_or_talk(stream):
    handle, clock = stream
    assert set(handle.stats) == {"h264", "rtsp_clients", "talk_active"}
    keyframe = _cpacket(
        ANAMORPHIC + b"\x00\x00\x01\x68pps\x00\x00\x01\x65private-picture",
        height=1080,
    )
    delta = _cpacket(b"\x00\x00\x01\x41p", frame_tag=0xE0, width=0, height=0)

    def script():
        initial = handle.stats["source"]
        assert initial["video"]["last_frame_age_seconds"] is None
        assert initial["video"]["measured_fps"] == 0.0
        assert initial["audio"]["status"] == "not_observed"
        clock.now += 0.0004
        yield _message(audio_cpacket(b"private-sound", channels=0) + keyframe)
        first = handle.stats
        assert handle.ready and not first["talk_active"]
        assert first["h264"]["audio_frames"] == 0
        assert first["source"]["audio"]["frames"] == 1
        assert first["source"]["video"]["stream_fps"] is None
        # A read must not round the original timestamps used by the next read.
        clock.now = 100.0506
        yield _message(delta)
        # Rounded ages coincide, but only the second sample is a full gap.
        for elapsed, expected in ((0.9996, 0), (1.0, 1)):
            clock.now = 100.0506 + elapsed
            video = handle.stats["source"]["video"]
            assert video["last_frame_age_seconds"] == 1.0
            assert video["gaps"] == expected
        clock.now = 102.0
        stats = handle.stats
        assert stats == handle.stats
        assert "private" not in json.dumps(stats, allow_nan=False)
        video = stats["source"]["video"]
        assert video == {
            "frames": 2,
            "first_frame_seconds": 0.0,
            "last_frame_seconds": 0.051,
            "last_frame_age_seconds": 1.949,
            "max_gap_seconds": 1.949,
            "gaps": 1,
            "codec": "h264",
            "width": 960,
            "height": 1080,
            "sample_aspect_ratio": "2:1",
            "display_aspect_ratio": "16:9",
            "display_width": 1920,
            "display_height": 1080,
            "measured_fps": 1.0,
            "stream_fps": 19.92,
            "declared_fps": 25.0,
        }
        audio = stats["source"]["audio"]
        assert audio["status"] == "supported"
        assert audio["codec"] == "g711_alaw"
        assert audio["sample_rate"] == 8000
        assert audio["raw_channels"] == 0 and audio["effective_channels"] == 1
        assert audio["last_frame_age_seconds"] == 2.0
        video["width"] = -1
        audio["frames"] = -1
        stats["lifetime"]["video_frames"] = -1
        assert handle.stats["source"]["video"]["width"] == 960
        yield _message(delta + audio_cpacket(codec=5))
        handle.close()
        raise TimeoutError

    _run(handle, script())
    handle.connector.create_lan_session.assert_called_once()
    final = handle.stats
    clock.now += 60
    assert handle.stats == final
    assert final["source"]["video"]["gaps"] == 1
    assert final["source"]["audio"]["gaps"] == 1
    assert final["source"]["audio"]["format_changed"]
    assert final["source"]["audio"]["frames"] == 2
    assert final["lifetime"]["video_frames"] == 3
    assert final["lifetime"]["audio_frames"] == 2
    assert final["lifetime"]["duration_seconds"] == 2


def test_same_message_has_one_arrival_and_restart_discards_metadata(stream):
    handle, clock = stream

    def script(payload):
        yield _message(payload)
        clock.now += 1
        handle.close()
        raise TimeoutError

    _run(handle, script(_cpacket(ANNEXB) * 2 + audio_cpacket(ms=1000)))
    stats = handle.stats
    assert stats["source"]["video"]["stream_fps"] is None
    assert stats["source"]["video"]["measured_fps"] == 2
    assert stats["source"]["audio"]["status"] == "invalid"
    assert stats["source"]["audio"]["frames"] == 1
    clock.now += 100
    _run(handle, script(_cpacket(ANNEXB, fps_raw=0, width=640, height=480)))
    restarted = handle.stats
    assert restarted["source"]["video"]["declared_fps"] is None
    assert restarted["source"]["video"]["width"] == 640
    assert restarted["source"]["audio"]["status"] == "not_observed"
    assert restarted["source"]["audio"]["last_frame_age_seconds"] is None
    assert restarted["lifetime"]["video_frames"] == 1
    assert restarted["lifetime"]["audio_frames"] == 0
    assert restarted["lifetime"]["duration_seconds"] == 1


def test_stats_match_standalone_probe_for_the_same_input(stream, monkeypatch):
    handle, clock = stream

    def script(*, live):
        frame = _cpacket(ANAMORPHIC, height=1080)
        clock.now += 0.25
        yield _message(frame[:12])
        clock.now += 0.25
        yield _message(frame[12:] + audio_cpacket(channels=0))
        clock.now += 0.5
        yield _message(frame)
        clock.now += 1
        if live:
            handle.close()
        raise TimeoutError

    _run(handle, script(live=True))
    source = handle.stats["source"]
    connection = MagicMock()
    monkeypatch.setattr(probe, "LanTcpSession", connection)
    monkeypatch.setattr(probe, "monotonic", clock.monotonic)
    messages = script(live=False)
    peer = connection.return_value.__enter__.return_value
    peer.recv_message.side_effect = lambda **_: next(messages)
    report = Camera(config=config()).probe(seconds=2)
    assert source["duration_seconds"] == report.seconds
    for track in ("video", "audio"):
        observed = source[track]
        observed.pop("last_frame_age_seconds")
        observed.pop("declared_fps", None)
        assert observed == asdict(getattr(report, track))
