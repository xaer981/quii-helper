"""Serve LAN-only RTSP with saved credentials, without cloud access.

Run ``python -m examples.lan_rtsp`` from the checkout root. Set the camera IP,
channel and stream in `.env` (CAMERA_STREAM accepts "high", "low", or numeric
ids); first save `data/stream_credentials.json` using
the explicit `quii-helper bootstrap` command or Python API. No key refresh is
attempted here. Add `reconnect=True` to `serve_rtsp()` to opt
into LAN recovery. Reopen the same RTSP URL after recovery if needed.
Read `stream.stats` before `stream.wait()` to inspect the running preview
without opening another connection. See docs/api.md#live-session-statistics.
For an optional JPEG, call `stream.snapshot("visitor.jpg")` or
`stream.snapshot_bytes()` before `stream.wait()`. This reuses the preview
and needs FFmpeg; playback alone does not. Pass square_pixels=True to
either snapshot method if a JPEG looks squeezed. For MP4 clips with optional
pre-event video, see `python -m examples.lan_rtsp_clip`.
"""

from quii_helper import Camera, CameraStreamCredentials, load_config
from quii_helper.support.log import configure_logging


def main() -> None:
    """Load the key/auth pair and serve local RTSP until interrupted.

    Missing/invalid credentials and producer errors propagate to the caller;
    neither cloud login nor a door command is sent.
    """
    configure_logging(replace_existing=True)
    config = load_config()
    saved = CameraStreamCredentials.load("data/stream_credentials.json")
    camera = Camera(config=saved.lan_config(config))
    try:
        with camera.serve_rtsp(port=8554) as stream:
            stream.wait()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
