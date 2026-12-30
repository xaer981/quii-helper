from collections import deque
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from typing import Any, TypedDict

from quii_helper.media.audio import CameraAudioFrame
from quii_helper.media.frames.assembler_state import (
    KEY_FRAME_TAGS,
    MEDIA_PACKET_TYPES,
    access_unit_from_frame,
    frame_info_from_parsed_frame,
)
from quii_helper.media.frames.parsing import QuiiCFramePack
from quii_helper.models.capture import MediaFrameSummary

AccessUnitSink = Callable[[bytes], None]


@dataclass
class H264Headers:
    """Keep only the decoder parameters of the current preview."""

    sps: bytes = b""
    pps: bytes = b""

    def observe(self, units: list[bytes]) -> tuple[bool, bool]:
        """Return (has video, has IDR), accepting split SPS/PPS delivery."""
        video = keyframe = False
        for unit in units:
            nal_type = unit[0] & 31
            if 1 <= nal_type <= 5:
                video = True
                keyframe = keyframe or nal_type == 5
            elif nal_type == 7 and len(unit) <= 4096:
                self.sps = unit
            elif nal_type == 8 and len(unit) <= 4096:
                self.pps = unit
        return video, keyframe

    def idr(self, units: list[bytes]) -> bytes:
        """Build one Annex B keyframe containing every IDR slice."""
        slices = [unit for unit in units if unit[0] & 31 == 5]
        return b"\x00\x00\x00\x01".join([b"", self.sps, self.pps, *slices])


class H264LiveStats(TypedDict):
    """Snapshot of counters for the current media assembler.

    Attributes:
        frames: Complete CPacket frames processed after keyframe gating.
        access_units: Produced H.264 access units.
        audio_frames: Audio frames passed to the optional audio sink.
        cframe_pack: Copy of framing counters, including buffered byte counts.
    """

    frames: int
    access_units: int
    audio_frames: int
    cframe_pack: dict[str, int]


@dataclass
class H264LiveAssembler:
    sink: AccessUnitSink | None = None
    packer: QuiiCFramePack = field(default_factory=QuiiCFramePack)
    frame_info: deque[MediaFrameSummary] = field(
        default_factory=lambda: deque(maxlen=128)
    )
    frame_count: int = 0
    access_unit_count: int = 0
    wait_for_keyframe: bool = False
    audio_sink: Callable[[CameraAudioFrame], None] | None = None
    audio_frame_count: int = 0
    frame_sink: Callable[[bytes, dict[str, Any]], None] | None = None
    audio_frame_observer: Callable[[dict[str, Any]], None] | None = None
    frames_observer: Callable[[list[dict[str, Any]]], None] | None = None

    def feed_message(self, decoded: Mapping[str, Any]) -> list[bytes]:
        header = decoded.get("header")
        if header is None or header.packet_type not in MEDIA_PACKET_TYPES:
            return []

        payload = decoded.get("payload", b"")
        if not isinstance(payload, bytes):
            return []

        access_units = []
        frames = self.packer.feed(payload)
        if frames and self.frames_observer is not None:
            self.frames_observer(frames)
        for frame in frames:
            if (
                frame["frame_tag"] == 0xE3
                and self.audio_frame_observer is not None
            ):
                self.audio_frame_observer(frame)
            if self.audio_sink is not None and frame["frame_tag"] == 0xE3:
                self.audio_sink(CameraAudioFrame.from_cpacket(frame))
                self.audio_frame_count += 1
            if self.wait_for_keyframe:
                if frame["frame_tag"] not in KEY_FRAME_TAGS:
                    continue
                self.wait_for_keyframe = False
            self.frame_count += 1
            self.frame_info.append(frame_info_from_parsed_frame(frame))
            access_unit = access_unit_from_frame(frame)
            if not access_unit:
                continue
            self.access_unit_count += 1
            access_units.append(access_unit)
            if self.frame_sink is not None:
                self.frame_sink(access_unit, frame)
            elif self.sink is not None:
                self.sink(access_unit)
        return access_units

    @property
    def stats(self) -> H264LiveStats:
        """Return independent counter dictionaries for the current assembler."""
        return {
            "frames": self.frame_count,
            "access_units": self.access_unit_count,
            "audio_frames": self.audio_frame_count,
            "cframe_pack": dict(self.packer.stats),
        }
