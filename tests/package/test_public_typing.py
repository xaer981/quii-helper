"""Check the same RTSP types that a library consumer's editor sees."""

import os
import subprocess
import sys
from pathlib import Path

import pytest

IMPORTS = """
from pathlib import Path

from quii_helper import Camera, CameraTalkSender
from quii_helper.camera.streaming import CameraRtspStream
from quii_helper.config import AutonomousConfig
"""


@pytest.mark.parametrize(
    "source,errors",
    [
        (
            """
def inspect_session(session: CameraRtspStream) -> tuple[int, bool, AutonomousConfig]:
    session.wait_ready(timeout_seconds=10)
    clip: Path = session.save_video(5, prebuffer_seconds=2, output_path="door.mp4")
    file: Path = Camera().snapshot(square_pixels=True)
    image: bytes = Camera().snapshot_bytes(timeout_seconds=10, square_pixels=True)
    path: Path = session.snapshot("visitor.jpg", square_pixels=True)
    jpeg: bytes = session.snapshot_bytes(timeout_seconds=10, square_pixels=True)
    frames: int = session.stats['h264']['frames']
    buffered: int = session.stats['h264']['cframe_pack']['trailing_partial_bytes']
    active: bool = session.stats['talk_active']
    stats = session.stats
    if "lifetime" in stats and "source" in stats and stats["source"] is not None:
        retries: int = stats["lifetime"]["reconnect_attempts"]
        fps: float | None = stats["source"]["video"]["declared_fps"]
        age: float | None = stats["source"]["audio"]["last_frame_age_seconds"]
        channels: int | None = stats["source"]["audio"]["effective_channels"]
    sender: CameraTalkSender = session.start_talk_sender()
    with sender as handle:
        handle.send_pcm(bytes(640))
        codec: int | None = handle.codec
    config: AutonomousConfig = session.connector.config
    return frames + buffered, active, config
""",
            [],
        ),
        (
            """
def invalid_session(session: CameraRtspStream) -> None:
    session.stats['rtsp_clients'] = 'not an integer'
    session.stats['h264']['missing_counter']
    session.stats['lifetime']['reconnects'] = 'wrong'
    session.connector.not_a_connector_method()
    session.start_talk_sender().send_pcm("not bytes")
""",
            [
                "[typeddict-item]",
                "[attr-defined]",
                "[arg-type]",
                "rtsp_clients",
                "missing_counter",
                "reconnects",
                "not_a_connector_method",
            ],
        ),
    ],
)
def test_consumer_rtsp_types_are_checked(source, errors, tmp_path):
    pytest.importorskip("mypy")
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "mypy",
            "--config-file",
            os.devnull,
            "--python-version",
            "3.10",
            "--follow-imports=silent",
            "--ignore-missing-imports",
            "--strict",
            "--no-incremental",
            "--cache-dir",
            str(tmp_path / "mypy"),
            "-c",
            IMPORTS + source,
        ],
        cwd=Path(__file__).resolve().parents[2],
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert result.returncode == (1 if errors else 0), (
        result.stdout + result.stderr
    )
    for error in errors:
        assert error in result.stdout
