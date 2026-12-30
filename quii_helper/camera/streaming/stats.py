"""Bounded input measurements for one RTSP producer run."""

from dataclasses import dataclass
from typing import TypedDict

from quii_helper.camera.runtime.probe import (
    AudioMeasurements,
    PreviewMeasurements,
    VideoMeasurements,
)


class RtspVideoStats(VideoMeasurements):
    """Video input for the current preview, before keyframe gating.

    Attributes:
        frames: Complete video frames received.
        first_frame_seconds: First arrival since setup, or None.
        last_frame_seconds: Latest arrival since setup, or None.
        last_frame_age_seconds: Time since the latest arrival, or None.
        gaps: Pauses of at least one second after the first frame.
        max_gap_seconds: Longest interval including the current pause, or None.
        codec: Last video codec observed, or None.
        width: Last nonzero encoded width in pixels, or None.
        height: Last nonzero encoded height in pixels, or None.
        sample_aspect_ratio: H.264 pixel width:height, or None if unknown.
        display_aspect_ratio: Picture width:height accounting for SAR, or None.
        display_width: Estimated square-pixel width, or None.
        display_height: Corresponding original height, or None.
        declared_fps: Last header rate, or None if missing or zero.
        measured_fps: Frames per second since setup, including initial delay.
        stream_fps: Rate between first and last arrivals, or None if unknown.
    """

    declared_fps: float | None
    last_frame_age_seconds: float | None


class RtspAudioStats(AudioMeasurements):
    """Incoming audio, even when RTSP audio output is disabled.

    Attributes:
        frames: Complete E3 frames received.
        first_frame_seconds: First arrival since setup, or None.
        last_frame_seconds: Latest arrival since setup, or None.
        last_frame_age_seconds: Time since the latest arrival, or None.
        gaps: Pauses of at least one second after the first frame.
        max_gap_seconds: Longest interval including the current pause, or None.
        status: Format support across the observed frames, not audibility.
        codec: Last audio codec observed, or None.
        sample_rate: Last sample rate in Hz, or None.
        raw_channels: Last advertised channel count, or None.
        effective_channels: Normalized count, or None if unknown.
        format_changed: Valid frames differed in codec, rate or effective channels.
    """

    last_frame_age_seconds: float | None


class RtspSourceStats(TypedDict):
    """Input since this preview finished setup, before keyframe gating.

    Attributes:
        duration_seconds: Elapsed time since setup for this source.
        video: Incoming video timing, dimensions and frame rates.
        audio: Incoming audio timing and format.
    """

    duration_seconds: float
    video: RtspVideoStats
    audio: RtspAudioStats


class RtspLifetimeStats(TypedDict):
    """Totals across all sources since the last start.

    Attributes:
        duration_seconds: Elapsed run time including setup and downtime.
        video_frames: Complete incoming video frames across all sources.
        audio_frames: Complete incoming audio frames across all sources.
        reconnect_attempts: LAN retries started, excluding the initial connection.
        reconnects: LAN recoveries that restored playback readiness.
    """

    duration_seconds: float
    video_frames: int
    audio_frames: int
    reconnect_attempts: int
    reconnects: int


@dataclass
class RtspMeasurements:
    """Updated and read under the stream lifecycle lock. Never retain frames."""

    started_at: float | None = None
    stopped_at: float | None = None
    current: PreviewMeasurements | None = None
    previous_video_frames: int = 0
    previous_audio_frames: int = 0
    reconnect_attempts: int = 0
    reconnects: int = 0

    def reset_source(self) -> None:
        if self.current is not None:
            self.previous_video_frames += self.current.video.frames
            self.previous_audio_frames += self.current.audio.frames
            self.current = None

    def source(self, now: float) -> RtspSourceStats | None:
        if self.current is None:
            return None
        seconds = now - self.current.started_at
        video, audio = self.current.video, self.current.audio
        return RtspSourceStats(
            duration_seconds=round(seconds, 3),
            video=RtspVideoStats(
                **video.snapshot(seconds),
                declared_fps=video.declared_fps,
                last_frame_age_seconds=video.age(seconds),
            ),
            audio=RtspAudioStats(
                **audio.snapshot(seconds),
                last_frame_age_seconds=audio.age(seconds),
            ),
        )

    def lifetime(self, now: float) -> RtspLifetimeStats:
        assert self.started_at is not None
        video, audio = self.previous_video_frames, self.previous_audio_frames
        if self.current is not None:
            video += self.current.video.frames
            audio += self.current.audio.frames
        return RtspLifetimeStats(
            duration_seconds=round(now - self.started_at, 3),
            video_frames=video,
            audio_frames=audio,
            reconnect_attempts=self.reconnect_attempts,
            reconnects=self.reconnects,
        )
