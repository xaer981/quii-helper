"""Bounded compressed preview history; synchronized by the RTSP server."""

import threading
import time
from collections import deque
from dataclasses import dataclass, field

from quii_helper.media.audio import CameraAudioFrame
from quii_helper.support.errors import CameraCaptureError, QuiiConnectionError

MAX_HISTORY_BYTES = 64 * 1024 * 1024
MAX_HISTORY_FRAMES = 16_384
MAX_CLIP_BYTES = 256 * 1024 * 1024
MAX_CLIP_FRAMES = 65_536


@dataclass(frozen=True, slots=True)
class VideoFrame:
    data: bytes = field(repr=False)
    keyframe: bool
    fps: float
    stamp: int
    milliseconds: int


Frame = VideoFrame | CameraAudioFrame


class Clip:
    """Keep immutable frame references; never wait or encode on the producer."""

    def __init__(self, deadline: float) -> None:
        self.deadline = deadline
        self.frames: list[Frame] = []
        self.size = 0
        self.fresh_video = False
        self.interrupted = threading.Event()
        self.overflow = False

    def append(self, frame: Frame, *, live: bool) -> None:
        if not self.frames and not (
            isinstance(frame, VideoFrame) and frame.keyframe
        ):
            return
        if (
            len(self.frames) >= MAX_CLIP_FRAMES
            or self.size + len(frame.data) > MAX_CLIP_BYTES
        ):
            self.overflow = True
            self.interrupted.set()
            return
        self.frames.append(frame)
        self.size += len(frame.data)
        if live and isinstance(frame, VideoFrame):
            self.fresh_video = True

    def wait(self) -> None:
        while (remaining := self.deadline - time.monotonic()) > 0:
            if self.interrupted.wait(min(remaining, 0.1)):
                break

    def check(self) -> None:
        if self.overflow:
            raise CameraCaptureError(
                "Recording buffer full; use a shorter clip"
            )
        if self.interrupted.is_set():
            raise QuiiConnectionError("Preview interrupted during recording")
        if not self.fresh_video:
            raise CameraCaptureError(
                "No decodable live video in the recording window"
            )


class PreviewRecorder:
    def __init__(self, seconds: float) -> None:
        self.seconds = seconds
        self.history: deque[tuple[float, Frame]] = deque()
        self.size = 0
        self.active: Clip | None = None

    @property
    def enabled(self) -> bool:
        return self.seconds > 0 or self.active is not None

    def reset(self) -> None:
        self.history.clear()
        self.size = 0
        if self.active is not None:
            self.active.interrupted.set()

    def begin(self, duration: float, prebuffer: float) -> Clip:
        if self.active is not None:
            raise RuntimeError("A recording is already in progress")
        now = time.monotonic()
        clip = Clip(now + duration)
        if prebuffer:
            for at, frame in self.history:
                if at >= now - prebuffer:
                    clip.append(frame, live=False)
        self.active = clip
        return clip

    def feed(self, frame: Frame) -> None:
        now = time.monotonic()
        clip = self.active
        if (
            clip is not None
            and now < clip.deadline
            and not clip.interrupted.is_set()
        ):
            clip.append(frame, live=True)
        if self.seconds:
            self.history.append((now, frame))
            self.size += len(frame.data)
            # Evict dependent frames too: the next clip must start on an IDR.
            while self.history:
                at, first = self.history[0]
                if (
                    at >= now - self.seconds
                    and self.size <= MAX_HISTORY_BYTES
                    and len(self.history) <= MAX_HISTORY_FRAMES
                    and isinstance(first, VideoFrame)
                    and first.keyframe
                ):
                    break
                self.history.popleft()
                self.size -= len(first.data)
