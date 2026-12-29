from typing import Any

from quii_helper.media.cpacket import parse_cpacket_header
from quii_helper.media.cpacket.constants import CPACKET_HEADER_LEN
from quii_helper.media.h264.core.annexb import first_start_code_offset


def parse_quii_media_frame_at(
    payload: bytes, offset: int
) -> dict[str, Any] | None:
    header = parse_cpacket_header(payload, offset)
    if header is None:
        return None

    total_len = int(header["total_len"])
    bitstream = payload[offset + CPACKET_HEADER_LEN : offset + total_len]
    return {
        **header,
        "bitstream": bitstream,
        "nal_offset": first_start_code_offset(bitstream),
    }
