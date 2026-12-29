"""Observe LAN talk control replies and both audio sources, without sending sound.

Run ``python -m examples.diagnose_lan_talk`` explicitly with saved credentials.
This reserves preview and talk connections and can contend with the app.
No cloud login, microphone, audio playback, outgoing media or door command.
"""

import argparse
import json
from dataclasses import replace

from quii_helper import CameraStreamCredentials, load_config
from quii_helper.protocols.tcp.probes.talk import diagnose_lan_talk
from quii_helper.protocols.tcp.talk.packets import (
    talk_channel as normalize_talk_channel,
)


def _talk_channel(value: str) -> int:
    """Validate a native selector before reading settings or credentials."""
    try:
        return normalize_talk_channel(int(value))
    except ValueError:
        raise argparse.ArgumentTypeError(
            "use an integer from 0 to 65535; 0 means generic 65535"
        ) from None


def main(argv: list[str] | None = None) -> None:
    """Print sanitized diagnostics; do not refresh the saved key."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--compare-d0",
        action="store_true",
        help=(
            "wait for video, then observe 10 s before and 10 s after the "
            "D0 receive-off ACK on the same connections; send no audio"
        ),
    )
    parser.add_argument(
        "--profile",
        choices=("current", "vhome", "veye"),
        default="current",
        help="identity fields only; run each comparison explicitly",
    )
    parser.add_argument(
        "--talk-channel",
        type=_talk_channel,
        default=65535,
        metavar="N",
        help=(
            "talk selector 0-65535 (default: 65535; 0 means 65535); "
            "does not change the preview channel"
        ),
    )
    args = parser.parse_args(argv)
    saved = CameraStreamCredentials.load("data/stream_credentials.json")
    config = replace(
        load_config(),
        connection_mode="lan",
        stream_key=saved.stream_key,
        auth_code=saved.auth_code,
    )
    try:
        report = diagnose_lan_talk(
            config,
            duration_seconds=20 if args.compare_d0 else 10,
            compare_d0=args.compare_d0,
            talk_channel=args.talk_channel,
            profile=args.profile,
        )
    except KeyboardInterrupt:
        return
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
