"""Read explicit H.264 pixel geometry without decoding or retaining media."""

import re
from dataclasses import dataclass
from fractions import Fraction

# H.264 Table E-1. Index 0 is unspecified; 255 carries two 16-bit values.
_SAR = (
    (0, 0),
    (1, 1),
    (12, 11),
    (10, 11),
    (16, 11),
    (40, 33),
    (24, 11),
    (20, 11),
    (32, 11),
    (80, 33),
    (18, 11),
    (15, 11),
    (64, 33),
    (160, 99),
    (4, 3),
    (3, 2),
    (2, 1),
)
_HIGH_PROFILES = {44, 83, 86, 100, 110, 118, 122, 128, 134, 135, 138, 139, 244}
_SPS = re.compile(rb"\x00\x00\x01[\x27\x47\x67]")
_MAX_SPS_BYTES = 4096


@dataclass(frozen=True)
class H264Geometry:
    """Cropped frame size, pixel aspect and nearest square-pixel width."""

    width: int
    height: int
    sar: Fraction
    display_width: int

    @property
    def dar(self) -> Fraction:
        return self.sar * self.width / self.height


def find_sps(annexb: bytes) -> bytes | None:
    """Return the SPS payload, None if absent, or empty bytes if ambiguous."""
    match = _SPS.search(annexb)
    if not match:
        return None
    start = match.end()
    end = annexb.find(b"\x00\x00\x01", start)
    if end < 0:
        end = len(annexb)
    if end - start > _MAX_SPS_BYTES or _SPS.search(annexb, end):
        return b""
    return annexb[start:end].rstrip(b"\x00")


class _Bits:
    def __init__(self, payload: bytes) -> None:
        rbsp = payload.replace(b"\x00\x00\x03", b"\x00\x00")
        self.bits = "".join(f"{byte:08b}" for byte in rbsp)
        self.pos = 0

    def read(self, count: int = 1) -> int:
        start = self.pos
        self.pos += count
        if self.pos > len(self.bits):
            raise ValueError
        return int(self.bits[start : self.pos], 2)

    def ue(self, maximum: int = 0x7FFFFFFF) -> int:
        """Bound Exp-Golomb prefix length and any counts used in loops."""
        first = self.bits.find("1", self.pos, self.pos + 32)
        if first < 0:
            raise ValueError
        zeros = first - self.pos
        self.pos = first
        value = self.read(zeros + 1) - 1
        if value > maximum:
            raise ValueError
        return value

    def skip_scaling_lists(self, count: int) -> None:
        for index in range(count):
            if not self.read():
                continue
            scale = 8
            for _ in range(16 if index < 6 else 64):
                delta = self.ue(256)
                signed = (delta + 1) // 2 if delta % 2 else -(delta // 2)
                scale = (scale + signed) % 256
                if not scale:
                    break


def _dimensions(bits: _Bits) -> tuple[int, int]:
    profile = bits.read(8)
    bits.read(16)  # Constraints and level.
    bits.ue(31)
    chroma = 1
    if profile in _HIGH_PROFILES:
        chroma = bits.ue(3)
        if chroma == 3:
            bits.read()  # separate_colour_plane_flag; crop units stay 1x1.
        bits.ue(6)
        bits.ue(6)
        bits.read()
        if bits.read():
            bits.skip_scaling_lists(12 if chroma == 3 else 8)
    elif profile not in {66, 77, 88}:
        raise ValueError

    bits.ue(12)  # log2_max_frame_num_minus4
    order = bits.ue(2)
    if order == 0:
        bits.ue(12)
    elif order == 1:
        bits.read()
        bits.ue()
        bits.ue()
        for _ in range(bits.ue(255)):
            bits.ue()
    bits.ue(16)
    bits.read()
    width = (bits.ue(1023) + 1) * 16
    height = (bits.ue(1023) + 1) * 16
    fields = 2 - bits.read()
    if fields == 2:
        bits.read()
    bits.read()  # direct_8x8_inference_flag
    if bits.read():
        width -= (bits.ue() + bits.ue()) * (2 if chroma in {1, 2} else 1)
        height -= (bits.ue() + bits.ue()) * (2 if chroma == 1 else 1)
    return width, height * fields


def sps_geometry(payload: bytes) -> H264Geometry | None:
    """Use only a declared, usable SAR. Never infer one from frame size."""
    if not payload or len(payload) > _MAX_SPS_BYTES:
        return None
    bits = _Bits(payload)
    try:
        width, height = _dimensions(bits)
        if not bits.read() or not bits.read():  # VUI and aspect_ratio_info
            return None
        index = bits.read(8)
        if index == 255:
            num, den = bits.read(16), bits.read(16)
        elif 0 < index < len(_SAR):
            num, den = _SAR[index]
        else:
            return None
    except ValueError:
        return None
    # At least eight VUI flags and the RBSP stop bit must still follow.
    if bits.bits.rfind("1") < bits.pos + 8:
        return None
    if not num or not den or min(width, height) <= 0:
        return None
    # Do not let an untrusted Extended_SAR request an unbounded allocation.
    display_width = (width * num + den // 2) // den
    if not (1 <= display_width <= 8192 and height <= 8192):
        return None
    if display_width * height > 16_777_216:
        return None
    return H264Geometry(width, height, Fraction(num, den), display_width)
