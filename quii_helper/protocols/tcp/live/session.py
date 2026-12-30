"""Direct-IP QUII session with supplied credentials and no cloud dependency."""

import hashlib
import hmac
import ipaddress
import math
import time
import warnings
from threading import Event
from typing import cast

from quii_helper.config import AutonomousConfig
from quii_helper.config.connection import validate_connection_options
from quii_helper.device.security.auth import encode_device_password
from quii_helper.device.security.streamkey import validate_stream_credentials
from quii_helper.models.packets import DecodedQuiiMessage
from quii_helper.protocols.quii.live_envelope import (
    build_live_play_packet_from_body,
)
from quii_helper.protocols.tcp.codec.message_codec import (
    DecodedTcpHeader,
    decode_tcp_header,
    decode_tcp_payload,
)
from quii_helper.protocols.tcp.transport.client import (
    QuiiClient,
    TcpTransportFactory,
)
from quii_helper.protocols.tcp.transport.socket_transport import (
    TcpSocketTransport,
)
from quii_helper.support.errors import ConfigurationError, QuiiConnectionError

MAX_TCP_PAYLOAD_BYTES = 5 * 1024 * 1024
COMMAND_TYPES = {0, 1, 5, 6, 7, 8, 9, 10, 12, 13, 14, 15, 17, 0xAA, 0xFE}
PLAY_REPLY_TYPES = {1, 12, 13, 17, 0xAA}


class LanTcpTransportError(QuiiConnectionError):
    """The LAN socket failed, independently of device rejection or parsing."""


class LanTcpConnectError(LanTcpTransportError):
    """TCP connection could not be established."""


class LanTcpRejectedError(QuiiConnectionError):
    """The device explicitly rejected LAN setup or play."""


def validate_lan_config(config: AutonomousConfig) -> None:
    """Validate only LAN playback inputs; never read assets or resolve hosts."""
    if config.connection_mode != "lan":
        raise ConfigurationError(
            "direct TCP playback requires connection_mode='lan'"
        )
    validate_connection_options(config.connection_mode, config.stream_port)
    for name, expected in (
        ("live_play_payload", "path"),
        ("live_inner", False),
        ("live_newcn", False),
    ):
        if getattr(config, name) != expected:
            # A stable warning location avoids duplicate RTSP preflight warnings.
            warnings.warn(
                f"{name} is ignored in LAN playback; using {name}={expected!r}. "
                "Non-default live options apply only to the cloud preview path.",
                UserWarning,
            )
    try:
        address = ipaddress.ip_address(config.device_host)
    except ValueError:
        raise ConfigurationError.for_setting(
            "CAMERA_DEVICE_HOST",
            "Set CAMERA_DEVICE_HOST to the camera's numeric IP address.",
            message="LAN playback requires an explicit device_host IP address",
        ) from None
    if address.is_unspecified or address.is_multicast:
        raise ConfigurationError.for_setting(
            "CAMERA_DEVICE_HOST",
            "Use the camera's unicast IP address.",
            message="LAN playback requires a unicast device_host IP address",
        )
    validate_stream_credentials(config.stream_key, config.auth_code)
    for name in ("channel", "stream"):
        value = getattr(config, name)
        maximum = 0xFFFF if name == "channel" else 0x100
        if (
            isinstance(value, bool)
            or not isinstance(value, int)
            or not 1 <= value <= maximum
        ):
            raise ConfigurationError.for_setting(
                f"CAMERA_{name.upper()}",
                f"Use an integer from 1 to {maximum}.",
                message=f"{name} must be an integer between 1 and {maximum}",
            )
    if (
        not math.isfinite(config.connect_timeout)
        or config.connect_timeout <= 0
    ):
        raise ConfigurationError("connect_timeout must be finite and positive")
    if (
        not math.isfinite(config.live_keepalive_interval)
        or config.live_keepalive_interval < 0
    ):
        raise ConfigurationError(
            "live_keepalive_interval must be finite and nonnegative"
        )


class LanTcpSession:
    """Own one TCP socket and yield decrypted messages for later media assembly.

    Only the native-checked AES-256/SHA256 profile with unencrypted media is
    supported initially. Other profiles fail closed rather than guessing keys.
    The caller supplies AUTH_CODE (raw or encoded) and the saved 32-byte key.
    No credentials are loaded, renewed or persisted by this class.
    """

    def __init__(
        self,
        config: AutonomousConfig,
        *,
        transport_factory: TcpTransportFactory = TcpSocketTransport,
    ) -> None:
        validate_lan_config(config)
        self.config = config
        self._key = config.stream_key.encode("utf-8")
        self._client = QuiiClient(
            config.device_host,
            config.stream_port,
            "adminapp2",
            encode_device_password(config.auth_code),
            f"/mode=real&idc={config.channel}&ids={config.stream}&ap=2",
            config.stream_key,
            transport_factory=transport_factory,
        )
        self._pending_header: DecodedTcpHeader | None = None
        self._opened = False
        self.play_accepted = False
        self._last_keepalive = 0.0
        self._closed = Event()

    def open(self) -> "LanTcpSession":
        """Connect, validate setup and send play; close on every startup failure."""
        if self._opened:
            return self
        if self._closed.is_set():
            raise QuiiConnectionError(
                "LAN TCP session is closed; create a new session to reconnect"
            )
        connected = False
        try:
            self._client.connect(timeout=self.config.connect_timeout)
            connected = True
            self._check_cancelled()
            self._client.send_setup()
            setup = self._client.recv_setup()
            self._check_cancelled()
            raw = cast(bytes, setup["raw"])
            if raw[0] != 0xA9:
                raise QuiiConnectionError("LAN TCP setup was rejected")
            if setup["status"] != 0:
                raise LanTcpRejectedError("LAN TCP setup was rejected")
            if setup["crypto_mode"] != 2 or raw[11] != 1:
                raise QuiiConnectionError(
                    "unsupported LAN TCP crypto/SHA profile; AES-256/SHA256 required"
                )
            self._client.send_live_open()
            self._opened = True
            self._last_keepalive = time.monotonic()
            self._check_cancelled()
            return self
        except BaseException as exc:
            self.close()
            if isinstance(
                exc, (OSError, RuntimeError, ValueError)
            ) and not isinstance(exc, QuiiConnectionError):
                error_type: type[QuiiConnectionError] = QuiiConnectionError
                if isinstance(exc, OSError):
                    error_type = (
                        LanTcpTransportError
                        if connected
                        else LanTcpConnectError
                    )
                raise error_type(
                    "LAN TCP startup failed; no cloud fallback attempted"
                ) from exc
            raise

    def recv_message(self, *, timeout: float = 1.0) -> DecodedQuiiMessage:
        """Read one bounded message, preserving header/body state on timeouts.

        A read timeout permits another read on the same session. A failed
        keepalive, invalid data, rejected play or EOF closes the session.
        """
        if not math.isfinite(timeout) or timeout <= 0:
            raise ValueError("timeout must be finite and positive")
        if not self._opened:
            raise QuiiConnectionError("LAN TCP session is not open")
        deadline = time.monotonic() + timeout
        try:
            self._maybe_send_keepalive(timeout)
            header = self._pending_header
            if header is None:
                header = decode_tcp_header(
                    self._read_before(32, deadline),
                    crypto_mode=2,
                    key=self._key,
                )
                self._validate_header(header)
                self._pending_header = header
            raw = self._read_before(header.read_size, deadline)
            self._check_cancelled()
            payload = decode_tcp_payload(
                header, raw, crypto_mode=2, key=self._key
            )
            self._pending_header = None
            if not header.is_media:
                self._check_command(header, payload)
            return {
                "header": header.header,
                "payload": payload,
                "is_media": header.is_media,
                "plausible": True,
            }
        except TimeoutError:
            raise
        except (OSError, ValueError, RuntimeError) as exc:
            self.close()
            if isinstance(exc, QuiiConnectionError):
                raise
            error_type = (
                LanTcpTransportError
                if isinstance(exc, OSError)
                else QuiiConnectionError
            )
            raise error_type(
                "LAN TCP receive failed; no cloud fallback attempted"
            ) from exc

    def _read_before(self, size: int, deadline: float) -> bytes:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError("LAN TCP message read timed out")
        self._client.transport.set_timeout(remaining)
        return self._client.recv_exact(size)

    def _validate_header(self, header: DecodedTcpHeader) -> None:
        if (
            header.header.packet_type not in COMMAND_TYPES
            and not header.is_media
        ):
            raise QuiiConnectionError(
                "invalid LAN TCP packet type (check saved credentials)"
            )
        if not 0 < header.read_size <= MAX_TCP_PAYLOAD_BYTES:
            raise QuiiConnectionError("invalid LAN TCP payload length")
        if header.is_media:
            if header.header.flag15 != 0:
                raise QuiiConnectionError(
                    "separate media encryption is not supported by this LAN profile"
                )
            if (
                header.command_payload_size % 16
                or header.command_payload_size > header.read_size
            ):
                raise QuiiConnectionError(
                    "invalid LAN TCP encrypted prefix length"
                )
            offset = header.header.flag16 | (header.header.flag17 << 8)
            if offset > header.read_size:
                raise QuiiConnectionError("invalid LAN TCP media offset")
        elif header.read_size % 16 or header.read_size < 32:
            raise QuiiConnectionError(
                "invalid LAN TCP encrypted command length"
            )

    def _check_command(self, header: DecodedTcpHeader, payload: bytes) -> None:
        # Native OnRecvCommand hashes the body only for transparent type 0xfe.
        size = (
            header.header.raw_size if header.header.packet_type == 0xFE else 0
        )
        digest = hashlib.sha256(header.header.raw + payload[:size]).digest()
        if size + 32 > len(payload) or not hmac.compare_digest(
            payload[size : size + 32], digest
        ):
            raise QuiiConnectionError("LAN TCP command SHA256 check failed")
        if header.header.packet_type in PLAY_REPLY_TYPES:
            if header.header.raw[11] != 0:
                raise LanTcpRejectedError(
                    f"LAN TCP play rejected with status {header.header.raw[11]}"
                )
            self.play_accepted = header.header.raw[12] == 1

    def _maybe_send_keepalive(self, timeout: float) -> None:
        interval = self.config.live_keepalive_interval
        now = time.monotonic()
        if (
            not self.play_accepted
            or interval == 0
            or now - self._last_keepalive < interval
        ):
            return
        # Native SendKeepAlive leaves all play flags zero.
        _, _, packet = build_live_play_packet_from_body(
            b"",
            packet_type=0,
            play_param=0,
            crypto_mode=2,
            key=self._key,
            encrypt=True,
        )
        self._client.transport.set_timeout(timeout)
        try:
            self._client.transport.send_all(packet)
        except TimeoutError as exc:
            # sendall may have sent a partial command. Never retry it in place.
            raise LanTcpTransportError("LAN TCP keepalive timed out") from exc
        self._last_keepalive = now

    def close(self) -> None:
        """Release the socket; safe after failure, cancellation or repeated calls."""
        self._closed.set()
        self._opened = False
        self.play_accepted = False
        self._pending_header = None
        self._client.close()

    def _check_cancelled(self) -> None:
        if self._closed.is_set():
            raise QuiiConnectionError("LAN TCP session was closed during I/O")

    def __enter__(self) -> "LanTcpSession":
        return self.open()

    def __exit__(self, exc_type: object, exc: object, tb: object) -> None:
        self.close()
