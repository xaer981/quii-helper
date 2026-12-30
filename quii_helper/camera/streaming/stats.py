"""Bounded input measurements for one RTSP producer run."""

from dataclasses import dataclass
from typing import TypedDict

from quii_helper.camera.runtime.probe import (
    AudioMeasurements,
    PreviewMeasurements,
    VideoMeasurements,
)


class RtspVideoStats(VideoMeasurements):
    """Video measurements plus the last header rate and frame age."""

    declared_fps: float | None
    last_frame_age_seconds: float | None


class RtspAudioStats(AudioMeasurements):
    """Audio measurements and time since the last complete E3 frame."""

    last_frame_age_seconds: float | None


class RtspSourceStats(TypedDict):
    """Input since this preview finished setup, before keyframe gating."""

    duration_seconds: float
    video: RtspVideoStats
    audio: RtspAudioStats


class RtspLifetimeStats(TypedDict):
    """Totals across all sources since the last start, including downtime."""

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
