"""Bounded LAN talk diagnostics, without a microphone or outgoing media."""

import math
import time
from collections import Counter
from queue import Empty, SimpleQueue
from threading import Event, Lock, Thread
from typing import Any
from uuid import uuid4

from quii_helper.config import AutonomousConfig
from quii_helper.media.audio import CameraAudioFrame
from quii_helper.media.frames.cframe_pack import QuiiCFramePack
from quii_helper.models.packets import DecodedQuiiMessage
from quii_helper.protocols.tcp.live.packet_builder import (
    validate_live_identity,
)
from quii_helper.protocols.tcp.live.session import (
    LanTcpSession,
    validate_lan_config,
)
from quii_helper.protocols.tcp.talk.packets import (
    talk_channel as normalize_talk_channel,
)
from quii_helper.protocols.tcp.talk.session import LanTalkSession
from quii_helper.protocols.tcp.transport.client import TcpTransportFactory
from quii_helper.protocols.tcp.transport.socket_transport import (
    TcpSocketTransport,
)
from quii_helper.support.errors import ConfigurationError

MAX_MESSAGE_BYTES = 1024 * 1024
MAX_SOURCE_BYTES = 32 * 1024 * 1024
MAX_FORMATS = 16


class _Traffic:
    def __init__(self, started: float) -> None:
        self._started = started
        self._lock = Lock()
        self._packer = QuiiCFramePack()
        self._counts: Counter[str] = Counter()
        self._packets: Counter[str] = Counter()
        self._formats: Counter[str] = Counter()
        self._dimensions: Counter[str] = Counter()
        self._first_audio: float | None = None
        self._limit_reached = False

    def feed(self, message: DecodedQuiiMessage) -> None:
        with self._lock:
            self._counts["messages"] += 1
            if not message["is_media"]:
                return
            payload = message["payload"]
            self._counts["media_bytes"] += len(payload)
            self._packets[f"{message['header'].packet_type:02x}"] += 1
            if (
                len(payload) > MAX_MESSAGE_BYTES
                or self._counts["media_bytes"] > MAX_SOURCE_BYTES
            ):
                self._limit_reached = True
                raise ValueError("talk diagnostic media budget exceeded")
            frames = self._packer.feed(payload)
            if (
                self._packer.stats["trailing_partial_bytes"]
                > MAX_MESSAGE_BYTES
            ):
                self._limit_reached = True
                raise ValueError(
                    "talk diagnostic partial-frame budget exceeded"
                )
            for frame in frames:
                if frame["frame_tag"] == 0xE3:
                    self._counts["audio_frames"] += 1
                    try:
                        audio = CameraAudioFrame.from_cpacket(frame)
                    except ValueError:
                        self._counts["invalid_audio_frames"] += 1
                        continue
                    if self._first_audio is None:
                        self._first_audio = round(
                            time.monotonic() - self._started, 3
                        )
                    self._counts["audio_bytes"] += len(audio.data)
                    key = f"{audio.codec}:{audio.sample_rate}:{audio.channels}"
                    self._bucket(self._formats, key)
                elif frame["frame_type"] in {0, 1, 9, 10}:
                    self._counts["video_frames"] += 1
                    key = f"{frame['width']}x{frame['height']}"
                    self._bucket(self._dimensions, key)

    def _bucket(self, counts: Counter[str], key: str) -> None:
        if key not in counts and len(counts) >= MAX_FORMATS:
            self._counts["other_formats"] += 1
        else:
            counts[key] += 1

    def frame_counts(self) -> dict[str, int]:
        """Snapshot completed frames without resetting the parser or limits."""
        with self._lock:
            return {
                key: self._counts[key]
                for key in (
                    "video_frames",
                    "audio_frames",
                    "invalid_audio_frames",
                    "audio_bytes",
                )
            }

    def summary(self) -> dict[str, Any]:
        with self._lock:
            return {
                **{
                    key: self._counts[key]
                    for key in (
                        "messages",
                        "media_bytes",
                        "video_frames",
                        "audio_frames",
                        "audio_bytes",
                        "invalid_audio_frames",
                        "other_formats",
                    )
                },
                "media_packets": dict(self._packets),
                "audio_codec_rate_channels": dict(self._formats),
                "video_dimensions": dict(self._dimensions),
                "first_audio_seconds": self._first_audio,
                "limit_reached": self._limit_reached,
                "cframe": dict(self._packer.stats),
            }


def diagnose_lan_talk(
    config: AutonomousConfig,
    *,
    duration_seconds: float = 10.0,
    talk_channel: int = 65535,
    compare_d0: bool = False,
    profile: str = "current",
    client_id: str = "",
    transport_factory: TcpTransportFactory = TcpSocketTransport,
) -> dict[str, Any]:
    """Observe preview and talk separately, without waiting for preview audio.

    Uses a saved LAN key/auth pair only. Setup/Open/C1/D1 and keepalives are
    sent, plus one D0 if explicitly requested. Never sends A2 media,
    microphone data, cloud requests or device settings.
    Opening talk reserves a conversation slot and may contend with an app;
    this is receive-only diagnostics, not a side-effect-free CGI query.

    Args:
        config: Valid LAN config; channel/stream select the preview panel.
        duration_seconds: Observation after talk becomes ready, 0 < N <= 60.
            Split equally in comparison mode. Connection, first video and
            receive-toggle ACK stages additionally use config.connect_timeout.
        talk_channel: Native generic selector 65535, or an explicit panel id.
            No automatic selector retries or fallback are performed.
        compare_d0: Wait for preview video, then compare both sources before
            and after disabling talk-side reception on the same connection.
        profile: Explicit identity comparison: current keeps path/empty IDs;
            vhome uses config.oem without commas for both CustomIDs; veye
            additionally sends the same ClientID on both connections.
            This selects identity fields, not a complete app emulation.
        client_id: Optional diagnostic identity for veye only. Otherwise one
            UUID is generated for this invocation, never a phone's identity.
        transport_factory: Existing TCP transport seam for offline tests.

    Returns:
        Sanitized counters, negotiated codec, validated Open/C/D statuses and
        failure-stage/exception types. No exception text, credentials, raw
        packets or audio/video payloads are retained in the report.
        Each source has separate CFrame state, a 1 MiB message/partial limit,
        a 32 MiB media budget and at most 16 format/dimension buckets.
        A missing C reply is None even if the native D-ready reply succeeded.
    """
    if (
        isinstance(duration_seconds, bool)
        or not isinstance(duration_seconds, (int, float))
        or not math.isfinite(duration_seconds)
        or not 0 < duration_seconds <= 60
    ):
        raise ValueError(
            "duration_seconds must be finite and between 0 and 60"
        )
    if not isinstance(compare_d0, bool):
        raise ValueError("compare_d0 must be a boolean")
    validate_lan_config(config)
    selector = normalize_talk_channel(talk_channel)
    if profile not in ("current", "vhome", "veye"):
        raise ConfigurationError("unsupported LAN talk diagnostic profile")
    if not isinstance(client_id, str):
        raise ConfigurationError("client_id must be a string")
    if profile != "veye" and client_id:
        raise ConfigurationError("client_id requires the veye profile")
    custom_id = None
    if profile != "current":
        if not isinstance(config.oem, str):
            raise ConfigurationError("diagnostic OEM must be a string")
        # Both QvCore.initParams implementations strip OEM commas for native.
        custom_id = config.oem.replace(",", "")
    if profile == "veye" and not client_id:
        client_id = uuid4().hex
    try:
        validate_live_identity(custom_id, client_id)
    except ValueError as exc:
        raise ConfigurationError(str(exc)) from None
    started = time.monotonic()
    preview_traffic, talk_traffic = _Traffic(started), _Traffic(started)
    stopped = Event()
    failures: SimpleQueue[dict[str, str]] = SimpleQueue()
    preview: LanTcpSession | None = None
    talk: LanTalkSession | None = None
    reader: Thread | None = None
    stage = "preview_create"
    startup_completed = False
    observation_started: float | None = None
    observation_seconds = 0.0
    windows: dict[str, Any] = {}

    def failed(where: str, error: Exception) -> None:
        cause = error.__cause__
        failures.put(
            {
                "stage": where,
                "type": type(error).__name__,
                "cause_type": type(cause).__name__ if cause else "",
            }
        )
        stopped.set()

    def read_preview() -> None:
        assert preview is not None and talk is not None
        try:
            while not stopped.is_set():
                try:
                    message = preview.recv_message(timeout=0.1)
                except TimeoutError:
                    continue
                preview_traffic.feed(message)
        except Exception as error:
            if not stopped.is_set():
                failed("preview_receive", error)
                # Interrupt a talk handshake if the selected preview failed.
                try:
                    talk.close()
                except Exception as close_error:
                    failed("talk_close", close_error)

    def observe(seconds: float) -> None:
        assert talk is not None
        deadline = time.monotonic() + seconds
        while not stopped.is_set():
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                break
            try:
                talk.recv_message(timeout=min(remaining, 0.1))
            except TimeoutError:
                continue

    def compare_receive_off() -> None:
        nonlocal stage
        assert talk is not None
        sources = {"preview": preview_traffic, "talk": talk_traffic}
        baseline = {k: v.frame_counts() for k, v in sources.items()}
        since = time.monotonic()

        def finish(name: str) -> None:
            nonlocal since
            now = time.monotonic()
            window: dict[str, Any] = {"seconds": round(now - since, 3)}
            for source, traffic in sources.items():
                counts = traffic.frame_counts()
                window[source] = {
                    k: n - baseline[source][k] for k, n in counts.items()
                }
                baseline[source] = counts
            windows[name] = window
            since = now

        stage = "before_d0"
        try:
            observe(duration_seconds / 2)
        finally:
            finish("before")
        if stopped.is_set():
            return
        stage = "d0_ack"
        try:
            talk.request_receive(False)
            # recv_message enforces the toggle deadline even under media load.
            while talk.receive_pending and not stopped.is_set():
                try:
                    talk.recv_message(timeout=0.1)
                except TimeoutError:
                    continue
        finally:
            finish("pending")
        if stopped.is_set():
            return
        stage = "after_d0"
        try:
            observe(duration_seconds / 2)
        finally:
            finish("after")

    try:
        preview = LanTcpSession(
            config,
            transport_factory=transport_factory,
            custom_id=custom_id,
            client_id=client_id,
        )
        stage = "talk_create"
        talk = LanTalkSession(
            config,
            channel=selector,
            transport_factory=transport_factory,
            message_observer=talk_traffic.feed,
            custom_id=custom_id,
            client_id=client_id,
        )
        stage = "preview_open"
        preview.open()
        if compare_d0:
            stage = "preview_video"
            deadline = time.monotonic() + config.connect_timeout
            while not preview_traffic.frame_counts()["video_frames"]:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise TimeoutError("no preview video before talk")
                try:
                    message = preview.recv_message(timeout=remaining)
                except TimeoutError:
                    continue
                preview_traffic.feed(message)
        reader = Thread(
            target=read_preview, name="quii-talk-probe-preview", daemon=True
        )
        reader.start()
        stage = "talk_open"
        if not stopped.is_set():
            talk.open()
            startup_completed = True
            observation_started = time.monotonic()
            stage = "talk_receive"
            if compare_d0:
                compare_receive_off()
            else:
                observe(duration_seconds)
    except Exception as error:
        failed(stage, error)
    finally:
        if observation_started is not None:
            observation_seconds = time.monotonic() - observation_started
        stopped.set()
        for name, connection in (("talk", talk), ("preview", preview)):
            if connection is None:
                continue
            try:
                connection.close()
            except Exception as error:
                failed(f"{name}_close", error)
        if reader is not None and reader.ident is not None:
            reader.join(timeout=2.0)
            if reader.is_alive():
                failed("preview_join", RuntimeError())
    errors = []
    while True:
        try:
            errors.append(failures.get_nowait())
        except Empty:
            break
    report = {
        "status": "failed" if errors else "completed",
        "identity_profile": profile,
        "identity": {
            "custom_id_present": custom_id is not None,
            "client_id_present": bool(client_id),
            "shared_between_connections": profile != "current",
        },
        "preview_channel": config.channel,
        "preview_stream": config.stream,
        "talk_channel": selector,
        "duration_seconds": duration_seconds,
        "observation_seconds": round(observation_seconds, 3),
        "elapsed_seconds": round(time.monotonic() - started, 3),
        "wait_for_preview_audio": False,
        "microphone_used": False,
        "audio_transmitted": False,
        "talk_startup_completed": startup_completed,
        "handshake": talk.handshake_diagnostics if talk else {},
        "codec": talk.codec if talk else None,
        "full_packet": talk.full_packet if talk else None,
        "preview": preview_traffic.summary(),
        "talk": talk_traffic.summary(),
        "errors": errors,
    }
    if compare_d0:
        report["d0_comparison"] = {
            "d0_status": talk.receive_status if talk else None,
            **windows,
        }
    return report
