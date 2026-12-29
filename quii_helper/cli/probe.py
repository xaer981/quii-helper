"""Short LAN-only preview measurements. Never persist or print frame data."""

import argparse
import json
import sys
from dataclasses import asdict, dataclass, replace
from time import monotonic
from typing import Any

from quii_helper.cli.presentation import print_status
from quii_helper.config import AutonomousConfig
from quii_helper.media.audio import CameraAudioFrame
from quii_helper.media.cpacket.header import cpacket_codec_name
from quii_helper.media.frames.assembler_state import VIDEO_FRAME_TAGS
from quii_helper.media.frames.cframe_pack import QuiiCFramePack
from quii_helper.media.h264.core.geometry import find_sps, sps_geometry
from quii_helper.protocols.tcp.live.session import (
    LanTcpConnectError,
    LanTcpRejectedError,
    LanTcpSession,
    LanTcpTransportError,
)


def probe_seconds(value: str) -> int:
    """Bound a single observation window, independently of capture settings."""
    try:
        seconds = int(value)
        if 1 <= seconds <= 60:
            return seconds
    except ValueError:
        pass
    raise argparse.ArgumentTypeError("use a whole number from 1 to 60")


@dataclass
class _Track:
    """Only shareable measurements belong here; times are relative to play."""

    frames: int = 0
    first_frame_seconds: float | None = None
    last_frame_seconds: float | None = None
    gaps: int = 0
    max_gap_seconds: float | None = None

    def _gap_until(self, elapsed: float) -> None:
        if self.last_frame_seconds is not None:
            gap = elapsed - self.last_frame_seconds
            self.max_gap_seconds = max(self.max_gap_seconds or 0.0, gap)
            if gap >= 1.0:
                self.gaps += 1

    def received(self, elapsed: float) -> None:
        if not self.frames:
            self.first_frame_seconds = elapsed
        self._gap_until(elapsed)
        self.last_frame_seconds = elapsed
        self.frames += 1

    def finish(self, seconds: int) -> None:
        # Count a stalled tail even if no subsequent frame arrives.
        self._gap_until(seconds)
        if self.last_frame_seconds is not None:
            self.last_frame_seconds = round(self.last_frame_seconds, 3)
        if self.first_frame_seconds is not None:
            self.first_frame_seconds = round(self.first_frame_seconds, 3)
        if self.max_gap_seconds is not None:
            self.max_gap_seconds = round(self.max_gap_seconds, 3)


@dataclass
class _Video(_Track):
    codec: str | None = None
    width: int | None = None
    height: int | None = None
    sample_aspect_ratio: str | None = None
    display_aspect_ratio: str | None = None
    display_width: int | None = None
    display_height: int | None = None
    measured_fps: float = 0.0
    stream_fps: float | None = None

    def observe(self, frame: dict[str, Any], elapsed: float) -> None:
        self.received(elapsed)
        previous = self.codec, self.width, self.height
        self.codec = cpacket_codec_name(frame["codec"])
        if frame["width"] and frame["height"]:
            self.width, self.height = frame["width"], frame["height"]
        sps = find_sps(frame["bitstream"]) if self.codec == "h264" else None
        if sps is None and previous == (self.codec, self.width, self.height):
            return
        self.sample_aspect_ratio = self.display_aspect_ratio = None
        self.display_width = self.display_height = None
        geometry = sps_geometry(sps) if sps else None
        if geometry is None or (geometry.width, geometry.height) != (
            self.width,
            self.height,
        ):
            return
        sar, dar = geometry.sar, geometry.dar
        self.sample_aspect_ratio = f"{sar.numerator}:{sar.denominator}"
        self.display_aspect_ratio = f"{dar.numerator}:{dar.denominator}"
        self.display_width = geometry.display_width
        self.display_height = geometry.height

    def finish(self, seconds: int) -> None:
        self.measured_fps = round(self.frames / seconds, 2)
        first, last = self.first_frame_seconds, self.last_frame_seconds
        # Use the original arrival times before _Track rounds them for display.
        if first is not None and last is not None and last > first:
            self.stream_fps = round((self.frames - 1) / (last - first), 2)
        super().finish(seconds)


@dataclass
class _Audio(_Track):
    status: str = "not_observed"
    codec: str | None = None
    sample_rate: int | None = None
    raw_channels: int | None = None
    effective_channels: int | None = None
    format_changed: bool = False

    def __post_init__(self) -> None:
        # Keep the last valid format out of the serialized report.
        self._last_format: tuple[int, int, int] | None = None

    def observe(self, frame: dict[str, Any], elapsed: float) -> None:
        self.received(elapsed)
        self.raw_channels = frame["channels"]
        self.sample_rate = frame["sample_rate"]
        try:
            audio = CameraAudioFrame.from_cpacket(frame)
        except ValueError:
            self.codec = f"codec_{frame['codec']}"
            self.effective_channels = None
            status = "invalid"
        else:
            self.codec = audio.codec_name
            self.effective_channels = audio.effective_channels
            current = audio.codec, audio.sample_rate, audio.effective_channels
            if self._last_format is not None and current != self._last_format:
                self.format_changed = True
            self._last_format = current
            status = "supported" if audio.is_g711_8khz_mono else "unsupported"
        self.status = (
            status if self.frames == 1 or self.status == status else "mixed"
        )


def _measure(config: AutonomousConfig, seconds: int) -> tuple[_Video, _Audio]:
    video, audio = _Video(), _Audio()
    packer = QuiiCFramePack()
    bounded = replace(config, connect_timeout=min(config.connect_timeout, 8.0))
    with LanTcpSession(bounded) as session:
        start = monotonic()
        deadline = start + seconds
        while (remaining := deadline - monotonic()) > 0:
            try:
                message = session.recv_message(timeout=min(remaining, 1.0))
            except TimeoutError:
                continue
            now = monotonic()
            if now >= deadline:
                break
            if not message["is_media"]:
                continue
            for frame in packer.feed(message["payload"]):
                if frame["frame_tag"] in VIDEO_FRAME_TAGS:
                    video.observe(frame, now - start)
                elif frame["frame_tag"] == 0xE3:
                    audio.observe(frame, now - start)
    video.finish(seconds)
    audio.finish(seconds)
    return video, audio


def probe_failure(status: str, hint: str, json_output: bool) -> int:
    """Report a failed measurement without serializing exception text."""
    if json_output:
        print(json.dumps({"schema_version": 1, "status": status}))
    else:
        print_status(f"LAN probe: {hint}", "bold red", file=sys.stderr)
    return 130 if status == "interrupted" else 1


def _timing(track: _Track) -> str:
    return (
        f"{track.frames} frames | first {track.first_frame_seconds}s | "
        f"gaps >=1s: {track.gaps} | longest interval {track.max_gap_seconds}s"
    )


def _print_tracks(video: _Video, audio: _Audio) -> None:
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
        video, audio = _measure(config, seconds)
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
        print(
            json.dumps(
                {
                    "schema_version": 1,
                    "status": "ok" if video.frames else "no_video",
                    "channel": config.channel,
                    "stream": config.stream,
                    "seconds": seconds,
                    "video": asdict(video),
                    "audio": asdict(audio),
                }
            )
        )
    else:
        _print_tracks(video, audio)
    return 0 if video.frames else 1
