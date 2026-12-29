"""Serve RTSP until interrupted, using CAMERA_CHANNEL and CAMERA_STREAM.

In LAN mode set STREAM_KEY and AUTH_CODE in the environment or .env.
For the JSON file saved by bootstrap, run python -m examples.lan_rtsp instead.
Set CAMERA_STREAM=high (main stream) or low (lower bandwidth) in .env;
numeric stream ids remain supported. This example does not override quality.
"""

from quii_helper import Camera, load_config
from quii_helper.support.log import configure_logging


def main() -> None:
    """Start RTSP serving with environment-backed settings."""
    configure_logging(replace_existing=True)
    camera = Camera(config=load_config())
    try:
        with camera.serve_rtsp(port=8554) as stream:
            stream.wait()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
