"""Record an MP4 on Enter using the existing LAN preview and saved pair.

Run `python -m examples.lan_rtsp_clip` from the checkout. Requires FFmpeg.
No cloud, audio, microphone or door commands. Use a private output directory.
"""

from quii_helper import Camera, CameraStreamCredentials, load_config


def main() -> None:
    """Keep up to ten seconds before Enter and collect fifteen seconds after."""
    saved = CameraStreamCredentials.load("data/stream_credentials.json")
    camera = Camera(config=saved.lan_config(load_config()), status=print)
    try:
        with camera.serve_rtsp(buffer_seconds=10) as session:
            session.wait_ready()
            print(f"Optional viewer: {session.url}")
            input("Let history accumulate, then press Enter to record: ")
            print("Collecting 15 seconds of live video...")
            path = session.save_video(15, prebuffer_seconds=10)
            print(f"Saved {path}")
    except (KeyboardInterrupt, EOFError):
        pass


if __name__ == "__main__":
    main()
