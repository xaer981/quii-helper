"""Redacted snapshots of one completed LAN preview measurement."""

from dataclasses import dataclass, field
from typing import Literal


@dataclass(frozen=True, kw_only=True)
class _ProbeTiming:
    frames: int
    first_frame_seconds: float | None
    last_frame_seconds: float | None
    gaps: int
    max_gap_seconds: float | None


@dataclass(frozen=True, kw_only=True)
class CameraProbeVideo(_ProbeTiming):
    """Observed video frames, not a guarantee of decodability.

    Attributes:
        frames: Complete video frames in the window.
        first_frame_seconds: First arrival relative to play, or None.
        last_frame_seconds: Last arrival relative to play, or None.
        gaps: Intervals of at least one second after the first frame, including the tail.
        max_gap_seconds: Longest such interval even if shorter than a second, or None.
        codec: Last video codec observed, or None.
        width: Last nonzero encoded width in pixels, or None.
        height: Last nonzero encoded height in pixels, or None.
        sample_aspect_ratio: H.264 pixel width:height, or None if unknown.
        display_aspect_ratio: Picture width:height accounting for pixel shape, or None.
        display_width: Estimated square-pixel width, or None.
        display_height: Corresponding original height, or None.
        measured_fps: Complete frames divided by the full observation time.
        stream_fps: Frame intervals per second from first to last arrival,
            or None without two distinct arrival times.
    """

    codec: str | None
    width: int | None
    height: int | None
    sample_aspect_ratio: str | None
    display_aspect_ratio: str | None
    display_width: int | None
    display_height: int | None
    measured_fps: float
    stream_fps: float | None


_AudioStatus = Literal[
    "not_observed", "supported", "unsupported", "invalid", "mixed"
]


@dataclass(frozen=True, kw_only=True)
class CameraProbeAudio(_ProbeTiming):
    """Observed audio format and timing, not a listening test.

    Attributes:
        frames: Complete audio frames in the window.
        first_frame_seconds: First arrival relative to play, or None.
        last_frame_seconds: Last arrival relative to play, or None.
        gaps: Intervals of at least one second after the first frame, including the tail.
        max_gap_seconds: Longest interval after the first frame, or None.
        status: Whether frames matched 8 kHz mono G.711, had another format,
            had invalid metadata, had mixed outcomes or were not observed.
        codec: Last audio codec observed, or None.
        sample_rate: Last sample rate in Hz, or None.
        raw_channels: Last channel count as advertised, or None.
        effective_channels: Last normalized channel count, or None if unknown.
        format_changed: Codec, rate or effective channels changed between valid frames.
    """

    status: _AudioStatus
    codec: str | None
    sample_rate: int | None
    raw_channels: int | None
    effective_channels: int | None
    format_changed: bool


@dataclass(frozen=True, kw_only=True)
class CameraProbeResult:
    """Completed LAN measurement; asdict() matches the CLI's probe JSON.

    Attributes:
        schema_version: Version of the redacted report format.
        status: "ok" if any complete video arrived, otherwise "no_video".
        channel: Selected preview panel.
        stream: Selected numeric stream.
        seconds: Observation window after setup, excluding connection time.
        video: Video frame, geometry and rate measurements.
        audio: Audio frame and format measurements, independent of video.
    """

    schema_version: int = field(default=1, init=False)
    status: Literal["ok", "no_video"]
    channel: int
    stream: int
    seconds: int
    video: CameraProbeVideo
    audio: CameraProbeAudio
