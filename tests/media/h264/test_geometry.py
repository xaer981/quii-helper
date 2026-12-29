"""Synthetic H.264 SPS fixtures; no decoder required for probe metadata."""

from fractions import Fraction

import pytest

from quii_helper.media.h264.core.geometry import (
    H264Geometry,
    find_sps,
    sps_geometry,
)

ANAMORPHIC = bytes.fromhex(
    "00000001 67640020acd940f0089f97101000000300100000030280f1831960"
)


@pytest.mark.parametrize(
    "nal,width,height,sar,display",
    [
        (ANAMORPHIC[4:], 960, 1080, (2, 1), 1920),  # Cropped from 1088.
        (
            bytes.fromhex("6742c01eda0280f6c044000003000400000300a03c58ba80"),
            640,
            480,
            (1, 1),
            640,
        ),
        (
            bytes.fromhex(
                "67640028acd940760227e5c044000003000400000300a03c60c658"
            ),
            1888,
            1080,
            (1, 1),
            1888,
        ),
        (
            bytes.fromhex(
                "6764001eacd940b424dff8008000788000000300800000140f8a14cb"
            ),
            720,
            576,
            (16, 15),
            768,  # Interlaced, Extended_SAR.
        ),
        (
            bytes.fromhex(
                "6764000aacd9447bff0025001d1000000300100000030280f1225960"
            ),
            64,
            48,
            (37, 29),
            82,  # Round width, not DAR.
        ),
        (
            bytes.fromhex(
                "67f4000c919b28283f61e2000003000200000300501e28532c"
            ),
            320,
            240,
            (3, 2),
            480,  # High 4:4:4.
        ),
    ],
)
def test_geometry_from_mixed_annexb_prefixes(nal, width, height, sar, display):
    data = (
        b"\x00\x00\x01\x09\xf0\x00\x00\x01" + nal + b"\x00\x00\x00\x01\x68pps"
    )
    payload = find_sps(data)
    assert payload == nal[1:]
    geometry = sps_geometry(payload)
    assert geometry == H264Geometry(width, height, Fraction(*sar), display)
    assert geometry.dar == Fraction(width, height) * Fraction(*sar)


def test_scaling_lists_and_picture_order_cycle_precede_the_aspect_ratio():
    # Checked with FFmpeg trace_headers: two scaling lists, POC type 1,
    # one cycle offset, aspect_ratio_idc 16.
    payload = bytes.fromhex("640034adffffc220535423d88004")
    assert sps_geometry(payload) == H264Geometry(64, 48, Fraction(2), 128)


def test_square_pixel_target_must_fit_both_limits():
    # Both pictures expand to 8192 wide. Only the first fits the pixel budget.
    assert sps_geometry(bytes.fromhex("640034ace801000101b10008")) == (
        H264Geometry(4096, 2048, Fraction(2), 8192)
    )
    assert sps_geometry(bytes.fromhex("640034ace80100010fb10008")) is None


@pytest.mark.parametrize(
    "payload",
    [
        b"",
        bytes.fromhex("ff0034ace847b10008"),  # Unknown profile.
        bytes.fromhex("6400340420"),  # SPS id exceeds 31.
        bytes.fromhex("640034ace847b00008"),  # Unspecified SAR.
        bytes.fromhex("640034ace847b11008"),  # Reserved aspect_ratio_idc.
        bytes.fromhex("640034ace847b108"),  # Truncated after aspect_ratio_idc.
        b"\x64\x00\x20" + bytes(200) + b"\x01",  # Invalid Golomb code.
        ANAMORPHIC[5:13],  # Truncated VUI.
        ANAMORPHIC[5:] + bytes(4096),
        bytes.fromhex(
            "64000aacd9447a1000000300100000030280f1225960"
        ),  # No SAR.
        bytes.fromhex(
            "64000aacd9447bff0000001d1000000300100000030280f1225960"
        ),
        bytes.fromhex(
            "64000aacd9447bff002500001000000300100000030280f1225960"
        ),
        bytes.fromhex(
            "64000aacd9447bffffff00011000000300100000030280f1225960"
        ),
        bytes.fromhex(
            "64000aacd9447bff0001ffff1000000300100000030280f1225960"
        ),
    ],
)
def test_missing_invalid_or_unsafe_sar_is_unknown(payload):
    assert sps_geometry(payload) is None


def test_absent_and_ambiguous_headers_are_distinct():
    assert find_sps(b"\x00\x00\x01\x41delta") is None
    assert find_sps(ANAMORPHIC * 2) == b""
    assert find_sps(ANAMORPHIC + b"A" * 4096) == b""
