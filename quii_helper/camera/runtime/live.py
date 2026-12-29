"""Shared live media decoding without writing capture artifacts."""

import threading
import time
from collections.abc import Callable
from pathlib import Path

from quii_helper.camera.connection.session import CameraConnector
from quii_helper.media.h264.io.ffmpeg import render_h264_jpeg
from quii_helper.models.packets import DecodedQuiiMessage
from quii_helper.preview.outputs.manager.artifacts import (
    PreviewArtifactManager,
)
from quii_helper.preview.pipeline.config import PreviewCaptureSettings
from quii_helper.preview.pipeline.stream import TunnelPacketStream
from quii_helper.preview.processing.packets.processor import (
    PreviewPacketProcessor,
)
from quii_helper.protocols.tcp.live.session import LanTcpSession
from quii_helper.streaming.h264.live import H264Headers, H264LiveAssembler
from quii_helper.streaming.rtp.h264 import annexb_nal_units
from quii_helper.support.errors import CameraCaptureError


def validate_timeout(timeout_seconds: float) -> None:
    if (
        isinstance(timeout_seconds, bool)
        or not isinstance(timeout_seconds, (int, float))
        or not 0 < timeout_seconds <= threading.TIMEOUT_MAX
    ):
        raise ValueError("timeout_seconds must be finite and positive")


def validate_square_pixels(square_pixels: bool) -> None:
    if not isinstance(square_pixels, bool):
        raise ValueError("square_pixels must be a boolean")


def live_processor(
    settings: PreviewCaptureSettings,
    data_dir: Path,
    key: str,
    emit: Callable[[object], None],
    sink: Callable[[DecodedQuiiMessage], None],
) -> PreviewPacketProcessor:
    artifacts = PreviewArtifactManager(
        diagnostics_enabled=False,
        data_dir=data_dir,
        direct_blob_sample_limit=settings.direct_blob_sample_limit,
        wrapped_tail_sample_limit=settings.wrapped_tail_sample_limit,
        fragment_partial_sample_limit=settings.fragment_partial_sample_limit,
    )
    return PreviewPacketProcessor(
        key=key,
        artifacts=artifacts,
        fragment_partial_collector=artifacts.create_fragment_partial_collector(
            key=key
        ),
        emit=emit,
        min_media_messages=settings.min_media_messages,
        max_media_messages=settings.max_media_messages,
        direct_blob_summary_limit=settings.direct_blob_summary_limit,
        media_message_sink=sink,
        store_media_messages=False,
    )


def capture_jpeg(
    connector: CameraConnector,
    settings: PreviewCaptureSettings,
    data_dir: Path,
    emit: Callable[[object], None],
    timeout_seconds: float,
    *,
    square_pixels: bool = False,
) -> bytes:
    """Close the one-shot preview before invoking FFmpeg over pipes."""
    validate_timeout(timeout_seconds)
    validate_square_pixels(square_pixels)
    headers = H264Headers()
    assembler = H264LiveAssembler()
    keyframe = b""

    def receive(message: DecodedQuiiMessage) -> None:
        nonlocal keyframe
        if keyframe:
            return
        for access_unit in assembler.feed_message(message):
            units = annexb_nal_units(access_unit)
            _, idr = headers.observe(units)
            if idr and headers.sps and headers.pps:
                keyframe = headers.idr(units)
                break

    with connector.connect() as session:
        if isinstance(session, LanTcpSession):
            assembler.wait_for_keyframe = True
            deadline = time.monotonic() + timeout_seconds
            while (
                not keyframe and (remaining := deadline - time.monotonic()) > 0
            ):
                try:
                    message = session.recv_message(timeout=min(1.0, remaining))
                except TimeoutError:
                    continue
                receive(message)
        else:
            session.start_live_preview()
            processor = live_processor(
                settings,
                data_dir,
                session.credentials.data_encode_key,
                emit,
                receive,
            )
            for packet in TunnelPacketStream(session.tunnel).live_packets(
                duration=timeout_seconds,
                timeout=min(1.0, timeout_seconds),
                keepalive_credentials=session.credentials,
            ):
                processor.process_packet(packet, phase="live")
                if keyframe:
                    break
    if not keyframe:
        raise CameraCaptureError("Snapshot timed out waiting for a keyframe")
    return render_h264_jpeg(
        keyframe, timeout=timeout_seconds, square_pixels=square_pixels
    )
