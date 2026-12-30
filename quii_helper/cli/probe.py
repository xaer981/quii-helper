"""Present short LAN measurements without exposing credentials or media."""

import argparse
import json
import sys
from dataclasses import asdict

from quii_helper.camera.outputs.probe import CameraProbeAudio, CameraProbeVideo
from quii_helper.camera.runtime.probe import (
    measure_lan_preview,
    validate_probe_seconds,
)
from quii_helper.cli.presentation import print_status
from quii_helper.config import AutonomousConfig
from quii_helper.protocols.tcp.live.session import (
    LanTcpConnectError,
    LanTcpRejectedError,
    LanTcpTransportError,
)


def probe_seconds(value: str) -> int:
    """Bound a single observation window, independently of capture settings."""
    try:
        return validate_probe_seconds(int(value))
    except ValueError:
        raise argparse.ArgumentTypeError(
            "use a whole number from 1 to 60"
        ) from None


def probe_failure(status: str, hint: str, json_output: bool) -> int:
    """Report a failed measurement without serializing exception text."""
    if json_output:
        print(json.dumps({"schema_version": 1, "status": status}))
    else:
        print_status(f"LAN probe: {hint}", "bold red", file=sys.stderr)
    return 130 if status == "interrupted" else 1


def _timing(track: CameraProbeVideo | CameraProbeAudio) -> str:
    return (
        f"{track.frames} frames | first {track.first_frame_seconds}s | "
        f"gaps >=1s: {track.gaps} | longest interval {track.max_gap_seconds}s"
    )


def _print_tracks(video: CameraProbeVideo, audio: CameraProbeAudio) -> None:
    if video.frames:
        size = (
            f"{video.width}x{video.height}" if video.width else "size unknown"
        )
        rate = (
            f"{video.stream_fps:.2f}"
            if video.stream_fps is not None
            else "N/A"
        )
        print_status(
            f"Video: {video.codec} | {size} | "
            f"{video.measured_fps:.2f} measured FPS | {rate} stream FPS",
            "bold green",
        )
        display = (
            f"{video.display_width}x{video.display_height}"
            if video.display_width
            else "N/A"
        )
        print(
            f"  SAR: {video.sample_aspect_ratio or 'N/A'} | "
            f"DAR: {video.display_aspect_ratio or 'N/A'} | Display: {display}"
        )
        print(f"  {_timing(video)}")
    else:
        print_status(
            "Video: no complete frames (stream FPS: N/A). Check CAMERA_CHANNEL and CAMERA_STREAM.",
            "bold red",
        )
    if audio.frames:
        stable = audio.status == "supported" and not audio.format_changed
        print_status(
            f"Audio: {audio.status} | {audio.codec} | {audio.sample_rate} Hz | "
            f"channels {audio.raw_channels} raw, {audio.effective_channels or 'unknown'} effective",
            "bold green" if stable else "yellow",
        )
        if audio.format_changed:
            print_status(
                "  Audio format changed: RTSP audio may stop or MP4 may lose audio.",
                "yellow",
            )
        print(f"  {_timing(audio)}")
    else:
        print_status("Audio: no frames observed in this window.", "yellow")


def run_probe(
    config: AutonomousConfig, seconds: int, *, json_output: bool
) -> int:
    """Measure one preview without retries, playback, recording or cloud access."""
    try:
        if not json_output:
            print_status(
                f"LAN probe | channel {config.channel} | stream {config.stream} | "
                f"{seconds}s after setup | Ctrl+C to stop",
                "cyan",
            )
        report = measure_lan_preview(config, seconds)
    except KeyboardInterrupt:
        return probe_failure("interrupted", "Interrupted.", json_output)
    except LanTcpConnectError:
        return probe_failure(
            "connect_failed",
            "Cannot connect. Check CAMERA_DEVICE_HOST and CAMERA_STREAM_PORT.",
            json_output,
        )
    except LanTcpRejectedError:
        return probe_failure(
            "rejected",
            "Camera rejected preview. Check the saved credentials and stream selection.",
            json_output,
        )
    except LanTcpTransportError:
        return probe_failure(
            "transport_error",
            "LAN connection lost or setup timed out.",
            json_output,
        )
    except (OSError, ValueError, RuntimeError):
        return probe_failure(
            "preview_failed",
            "Check the saved credentials and LAN protocol compatibility.",
            json_output,
        )

    if json_output:
        print(json.dumps(asdict(report)))
    else:
        _print_tracks(report.video, report.audio)
    return 0 if report.status == "ok" else 1
