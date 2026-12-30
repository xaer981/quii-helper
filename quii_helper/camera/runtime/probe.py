"""Measure a single direct preview for both Camera.probe and the CLI."""

from dataclasses import dataclass, replace
from math import isfinite
from time import monotonic
from typing import Any

from quii_helper.camera.outputs.probe import (
    CameraProbeAudio,
    CameraProbeResult,
    CameraProbeVideo,
    _AudioStatus,
)
from quii_helper.config import AutonomousConfig
from quii_helper.media.audio import CameraAudioFrame
from quii_helper.media.cpacket.header import cpacket_codec_name
from quii_helper.media.frames.assembler_state import VIDEO_FRAME_TAGS
from quii_helper.media.frames.cframe_pack import QuiiCFramePack
from quii_helper.media.h264.core.geometry import find_sps, sps_geometry
from quii_helper.protocols.tcp.live.session import LanTcpSession


def validate_probe_seconds(seconds: int) -> int:
    """Require whole seconds and reject booleans before opening a preview."""
    if type(seconds) is not int or not 1 <= seconds <= 60:
        raise ValueError("use a whole number from 1 to 60")
    return seconds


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

    def result(self, seconds: int) -> CameraProbeVideo:
        first, last = self.first_frame_seconds, self.last_frame_seconds
        # Compute the rate before rounding arrival times for the report.
        rate = None
        if first is not None and last is not None and last > first:
            rate = round((self.frames - 1) / (last - first), 2)
        self.finish(seconds)
        return CameraProbeVideo(
            frames=self.frames,
            first_frame_seconds=self.first_frame_seconds,
            last_frame_seconds=self.last_frame_seconds,
            gaps=self.gaps,
            max_gap_seconds=self.max_gap_seconds,
            codec=self.codec,
            width=self.width,
            height=self.height,
            sample_aspect_ratio=self.sample_aspect_ratio,
            display_aspect_ratio=self.display_aspect_ratio,
            display_width=self.display_width,
            display_height=self.display_height,
            measured_fps=round(self.frames / seconds, 2),
            stream_fps=rate,
        )


@dataclass
class _Audio(_Track):
    status: _AudioStatus = "not_observed"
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
            status: _AudioStatus = "invalid"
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

    def result(self, seconds: int) -> CameraProbeAudio:
        self.finish(seconds)
        return CameraProbeAudio(
            frames=self.frames,
            first_frame_seconds=self.first_frame_seconds,
            last_frame_seconds=self.last_frame_seconds,
            gaps=self.gaps,
            max_gap_seconds=self.max_gap_seconds,
            status=self.status,
            codec=self.codec,
            sample_rate=self.sample_rate,
            raw_channels=self.raw_channels,
            effective_channels=self.effective_channels,
            format_changed=self.format_changed,
        )


def measure_lan_preview(
    config: AutonomousConfig, seconds: int
) -> CameraProbeResult:
    """Open one LAN session. Discard frames and close even on cancellation."""
    validate_probe_seconds(seconds)
    video, audio = _Video(), _Audio()
    packer = QuiiCFramePack()
    if isfinite(config.connect_timeout) and config.connect_timeout > 8.0:
        config = replace(config, connect_timeout=8.0)
    with LanTcpSession(config) as session:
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
    return CameraProbeResult(
        status="ok" if video.frames else "no_video",
        channel=config.channel,
        stream=config.stream,
        seconds=seconds,
        video=video.result(seconds),
        audio=audio.result(seconds),
    )
