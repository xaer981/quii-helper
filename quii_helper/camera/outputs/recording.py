"""Render a completed preview clip on the calling thread."""

import warnings
from pathlib import Path
from tempfile import TemporaryDirectory

from quii_helper.io.paths import (
    release_output_reservation,
    timestamped_output_base,
)
from quii_helper.media.audio.recording import AudioRecording
from quii_helper.media.h264.core.analysis import analyze_h264_annexb_stream
from quii_helper.media.h264.io.ffmpeg import write_h264_mp4_if_decodable
from quii_helper.streaming.rtsp.recording import Frame, VideoFrame
from quii_helper.support.errors import MediaRenderError


def write_recording(
    frames: list[Frame], target: Path | None, data_dir: Path
) -> Path:
    """Publish only a complete MP4; keep temporary streams off the final path."""
    base = None
    if target is None:
        base = timestamped_output_base(data_dir)
        target = base.with_suffix(".mp4")
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(
            prefix=".quii-clip-", dir=target.parent
        ) as temp:
            output = Path(temp) / "clip.mp4"
            _render(frames, output)
            if base is None:
                output.replace(target)
            else:
                target.hardlink_to(output)
        return target
    finally:
        if base is not None:
            release_output_reservation(base)


def _render(frames: list[Frame], output: Path) -> None:
    first = frames[0]
    if not isinstance(first, VideoFrame) or not first.keyframe:
        raise MediaRenderError("Recording must start with a keyframe")
    audio = AudioRecording()
    audio.start_video(
        {"frame_stamp": first.stamp, "frame_ms": first.milliseconds}
    )
    raw = output.with_suffix(".h264")
    count = 0
    with raw.open("xb") as stream:
        for frame in frames:
            if isinstance(frame, VideoFrame):
                stream.write(frame.data)
                count += 1
            else:
                audio.feed(frame)

    duration = count / first.fps if first.fps > 0 else None
    if audio.data and (duration is None or audio.offset_seconds >= duration):
        warnings.warn(
            "MP4 audio timing unavailable; writing video-only",
            UserWarning,
            stacklevel=2,
        )
        audio.data.clear()
    ok, error, reason = write_h264_mp4_if_decodable(
        raw,
        output,
        analyze_h264_annexb_stream(first.data),
        input_fps=first.fps or None,
        audio=audio,
        duration_seconds=duration,
    )
    if not ok:
        raise MediaRenderError(
            f"Unable to render MP4: {error or reason or 'empty output'}"
        )
