"""Record MP4 using CAMERA_CHANNEL and CAMERA_STREAM from .env.

In LAN mode set STREAM_KEY and AUTH_CODE in the environment or .env.
This script does not read the JSON file saved by bootstrap.
CAMERA_STREAM accepts "high", "low", or numeric ids; quality is not overridden.
Available G.711 sound is included as AAC automatically. Missing/unsupported
audio leaves a video-only MP4; no separate audio stream or microphone is used.
Already running RTSP? Use `session.save_video(30)` instead. See lan_rtsp_clip.
"""

from pathlib import Path

from quii_helper import Camera, load_config
from quii_helper.support.log import configure_logging


def main(duration_seconds: float = 30.0) -> Path:
    """Capture a video clip and print the written path."""
    configure_logging(replace_existing=True)
    camera = Camera(config=load_config())
    path = camera.save_video(duration_seconds=duration_seconds)
    print(path)
    return path


if __name__ == "__main__":
    main()
