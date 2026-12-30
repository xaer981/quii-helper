from __future__ import annotations

import threading
import time
from collections.abc import Callable
from concurrent.futures import CancelledError
from concurrent.futures import TimeoutError as FutureTimeoutError
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, TypedDict

from quii_helper.camera.connection.session import CameraConnector
from quii_helper.camera.outputs.paths import (
    session_output_path,
    write_snapshot,
)
from quii_helper.camera.outputs.recording import write_recording
from quii_helper.camera.runtime.live import (
    live_processor,
    validate_square_pixels,
    validate_timeout,
)
from quii_helper.camera.runtime.probe import PreviewMeasurements
from quii_helper.camera.streaming.conversation import CameraConversationSession
from quii_helper.camera.streaming.stats import (
    RtspLifetimeStats,
    RtspMeasurements,
    RtspSourceStats,
)
from quii_helper.camera.streaming.talk import (
    CameraTalkSender,
    CameraTalkSession,
)
from quii_helper.media.h264.io.ffmpeg import render_h264_jpeg
from quii_helper.models.packets import DecodedQuiiMessage
from quii_helper.preview.pipeline.config import PreviewCaptureSettings
from quii_helper.preview.pipeline.stream import TunnelPacketStream
from quii_helper.protocols.tcp.live.session import (
    LanTcpSession,
    LanTcpTransportError,
)
from quii_helper.streaming.h264.live import H264LiveAssembler, H264LiveStats
from quii_helper.streaming.rtsp import RtspH264Server
from quii_helper.support.errors import (
    CameraCaptureError,
    ConfigurationError,
    QuiiConnectionError,
)

STREAM_PACKET_BATCH_SECONDS = 1.0
STREAM_PACKET_TIMEOUT_SECONDS = 1.0
LAN_VIDEO_STALL_SECONDS = 15.0
LAN_RECONNECT_DELAYS = (1.0, 2.0, 4.0)
LAN_RECONNECT_STABLE_SECONDS = 30.0
PRODUCER_JOIN_TIMEOUT_SECONDS = 2.0
PRODUCER_WAIT_INTERVAL_SECONDS = 0.1
LIVE_PREVIEW_SETUP_SEQ = 0
LIVE_PREVIEW_PLAY_SEQ = 1
LIVE_PREVIEW_SETUP_TIMEOUT_SECONDS = 3.0
EmitCallback = Callable[[object], None]
StatusCallback = Callable[[str], None]


class _RunningStats(TypedDict, total=False):
    source: RtspSourceStats | None
    lifetime: RtspLifetimeStats


class CameraRtspStreamStats(_RunningStats):
    """Snapshot of RTSP clients, current preview counters and talk state.

    Attributes:
        rtsp_clients: Current registered RTSP client count, not only PLAY clients.
        h264: Counters for the current assembler; reset when preview restarts.
        talk_active: Whether computer conversation or a PCM sender is active.
        source: Input measurements since setup, or None while connecting.
            Added on start and reset on each retry.
        lifetime: Frame totals, elapsed time and LAN recovery counts for this
            run. Added on start and frozen when the producer exits.
    """

    rtsp_clients: int
    h264: H264LiveStats
    talk_active: bool


@dataclass
class CameraRtspStream:
    """Running RTSP stream created by `Camera.serve_rtsp()`.

    The object starts an RTSP server
    and a background producer thread that reads camera preview packets,
    assembles H.264 access units, and publishes them to RTSP clients.

    Attributes:
        connector: Camera connector used to fetch credentials and open preview.
        preview_settings: Capture/packet processing settings.
        data_dir: Directory used for temporary artifact manager state.
        emit: Callback for structured debug summaries.
        status: Callback for user-facing status messages.
        host: Interface bound by the RTSP server.
        port: TCP port bound by the RTSP server.
        path: RTSP path exposed by the server.
        connection_mode: Explicit source selection; LAN never fetches credentials.
        reconnect: Retry a lost LAN source after the stream first becomes ready.
        audio: Include supported preview audio in RTSP; False is video-only.
        buffer_seconds: Maximum rolling history for MP4 clips. Zero disables it.
        server: Owned RTSP server; ordinary callers use url, ready and close().
        assembler: Current media assembler, replaced when the source restarts.
    """

    connector: CameraConnector
    preview_settings: PreviewCaptureSettings
    data_dir: Path
    emit: EmitCallback
    status: StatusCallback
    host: str = "127.0.0.1"
    port: int = 8554
    path: str = "/live"
    connection_mode: str = "cloud"
    audio: bool = False
    reconnect: bool = field(default=False, kw_only=True)
    buffer_seconds: float = field(default=0.0, kw_only=True)
    server: RtspH264Server = field(init=False)
    assembler: H264LiveAssembler = field(init=False)
    _stop_event: threading.Event = field(
        default_factory=threading.Event, init=False, repr=False
    )
    _thread: threading.Thread | None = field(default=None, init=False)
    _packet_stream: TunnelPacketStream | LanTcpSession | None = field(
        default=None, init=False, repr=False
    )
    _error: BaseException | None = field(default=None, init=False, repr=False)
    _started: bool = field(default=False, init=False)
    _ready_announced: bool = field(default=False, init=False)
    _measurements: RtspMeasurements = field(
        default_factory=RtspMeasurements, init=False, repr=False
    )
    _recovered_video_at: float | None = field(default=None, init=False)
    _lifecycle_lock: threading.RLock = field(
        default_factory=threading.RLock, init=False, repr=False
    )
    _closing: bool = field(default=False, init=False)
    _talk: CameraConversationSession | CameraTalkSender | None = field(
        default=None, init=False, repr=False
    )
    _talk_error: BaseException | None = field(
        default=None, init=False, repr=False
    )

    def __post_init__(self) -> None:
        if self.reconnect and self.connection_mode != "lan":
            raise ConfigurationError("RTSP reconnect requires LAN mode")
        if (
            isinstance(self.buffer_seconds, bool)
            or not isinstance(self.buffer_seconds, (int, float))
            or not 0 <= self.buffer_seconds <= threading.TIMEOUT_MAX
        ):
            raise ValueError("buffer_seconds must be finite and non-negative")
        self.server = RtspH264Server(
            host=self.host,
            port=self.port,
            path=self.path,
            audio=self.audio,
            wait_for_keyframe=self.reconnect,
            buffer_seconds=self.buffer_seconds,
        )
        self.assembler = self._new_assembler()

    def _new_assembler(
        self, *, wait_for_keyframe: bool = False
    ) -> H264LiveAssembler:
        return H264LiveAssembler(
            wait_for_keyframe=wait_for_keyframe,
            audio_sink=self.server.publish_audio if self.audio else None,
            frame_sink=self.server.publish_frame,
            audio_frame_observer=self._observe_audio_frame,
            frames_observer=self._observe_frames,
        )

    @property
    def url(self) -> str:
        """RTSP URL clients should open."""
        return self.server.url

    @property
    def ready(self) -> bool:
        """Whether the server accepts viewers and has playable media."""
        return self._media_ready and self.server.accepting_viewers

    @property
    def playback_started(self) -> bool:
        """Whether playable media became available at least once on this run."""
        # Read the sticky flag last in case playback drops during the check.
        return self.ready or self._ready_announced

    @property
    def _media_ready(self) -> bool:
        return (
            self.server.video_ready.is_set()
            and not self.server.stop_event.is_set()
            and (not self.audio or self.server.audio_format is not None)
        )

    @property
    def stats(self) -> CameraRtspStreamStats:
        """Return independent input and RTSP counters without opening a preview."""
        clients = self.server.client_count
        with self._lifecycle_lock:
            result = CameraRtspStreamStats(
                rtsp_clients=clients,
                h264=self.assembler.stats,
                talk_active=self.talk_active,
            )
            metrics = self._measurements
            if metrics.started_at is not None:
                now = metrics.stopped_at
                if now is None:
                    now = time.monotonic()
                result["source"] = metrics.source(now)
                result["lifetime"] = metrics.lifetime(now)
            return result

    def wait_ready(self, timeout_seconds: float = 15.0) -> None:
        """Wait for playable media, including audio if requested.

        Args:
            timeout_seconds: Positive maximum wait, also during LAN recovery.

        Raises:
            TimeoutError: Media did not become ready; the stream stays open.
            QuiiConnectionError: The stream stopped before becoming ready.
            RuntimeError: Called from the producer thread.
            ValueError: Invalid timeout.

        Background producer failures propagate as in `wait()`.
        """
        validate_timeout(timeout_seconds)
        if threading.current_thread() is self._thread:
            raise RuntimeError("wait_ready cannot block the preview producer")
        deadline = time.monotonic() + timeout_seconds
        while not self.ready:
            if self._error is not None:
                raise self._error
            if not self._started or self.server.stop_event.is_set():
                raise QuiiConnectionError("RTSP preview is not running")
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError("Timed out waiting for RTSP readiness")
            self.wait(timeout=min(remaining, PRODUCER_WAIT_INTERVAL_SECONDS))

    def snapshot_bytes(
        self, *, timeout_seconds: float = 5.0, square_pixels: bool = False
    ) -> bytes:
        """Return a fresh JPEG from this preview without opening a connection.

        No RTSP viewer or audio is required. FFmpeg runs in the caller.

        Args:
            timeout_seconds: Positive time budget in seconds for waiting
                for the next H.264 keyframe and converting it to JPEG.
            square_pixels: Correct an explicit H.264 pixel aspect ratio for
                this JPEG only. Keep the frame size if the ratio is unknown.

        Returns:
            JPEG bytes without writing any files.

        Raises:
            ValueError: Invalid timeout or square_pixels flag.
            QuiiConnectionError: Preview stopped or is reconnecting while waiting.
            CameraCaptureError: The keyframe wait exhausted the time budget.
            MediaRenderError: FFmpeg was unavailable, failed or timed out.
            RuntimeError: Called from the producer or while another snapshot
                is waiting for a frame or rendering it.
        """
        validate_timeout(timeout_seconds)
        validate_square_pixels(square_pixels)
        if threading.current_thread() is self._thread:
            raise RuntimeError("snapshot cannot block the preview producer")
        if self._stop_event.is_set():
            raise QuiiConnectionError("snapshot requires an active preview")

        deadline = time.monotonic() + timeout_seconds
        with self.server.snapshot_request() as request:
            try:
                frame = request.result(timeout=deadline - time.monotonic())
            except CancelledError as exc:
                raise QuiiConnectionError(
                    "Preview interrupted while waiting for a snapshot"
                ) from exc
            except FutureTimeoutError as exc:
                raise CameraCaptureError(
                    "Snapshot timed out waiting for a keyframe"
                ) from exc
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise CameraCaptureError("Snapshot timed out before rendering")
            return render_h264_jpeg(
                frame, timeout=remaining, square_pixels=square_pixels
            )

    def snapshot(
        self,
        output_path: str | Path | None = None,
        *,
        timeout_seconds: float = 5.0,
        square_pixels: bool = False,
    ) -> Path:
        """Save a fresh JPEG using `snapshot_bytes()` on this preview.

        Capture and rendering errors propagate as documented by `snapshot_bytes()`.

        Args:
            output_path: A `.jpg` path or suffixless base. An explicit target
                can be replaced. Omit for a timestamped file in `data_dir`.
            timeout_seconds: Seconds for frame selection and conversion,
                excluding file I/O.
            square_pixels: Correct an explicit H.264 pixel aspect ratio
                for this JPEG only.

        Returns:
            Absolute path to the saved JPEG.

        Raises:
            ValueError: Invalid suffix, symlink target, timeout or flag.
            OSError: The file could not be written.
        """
        target = session_output_path(output_path, ".jpg")
        jpeg = self.snapshot_bytes(
            timeout_seconds=timeout_seconds, square_pixels=square_pixels
        )
        return write_snapshot(jpeg, target, self.data_dir)

    def save_video(
        self,
        duration_seconds: float,
        *,
        output_path: str | Path | None = None,
        prebuffer_seconds: float = 0.0,
    ) -> Path:
        """Record one MP4 from the active preview without opening a connection.

        Blocks the caller, not RTSP viewers. Audio follows the session's audio
        option. Recording starts at the first available IDR in the requested
        window. A short history, low FPS or sparse keyframes can shorten it.

        Args:
            duration_seconds: Positive live collection window after the call.
            output_path: Optional .mp4 path or suffixless base. A successful
                render replaces this file. Omit for a unique name in data_dir.
            prebuffer_seconds: Additional history to include, up to the
                buffer_seconds configured when starting the session.

        Returns:
            Absolute path to the completed MP4 file.

        Raises:
            ValueError: Invalid duration, prebuffer, or output path.
            RuntimeError: Duplicate recording or call from the producer.
            QuiiConnectionError: Inactive or interrupted preview.
            CameraCaptureError: No decodable live video or clip limit exceeded.
            MediaRenderError: FFmpeg failed to render the MP4.
            OSError: Could not write or publish the file.
        """
        if (
            isinstance(duration_seconds, bool)
            or not isinstance(duration_seconds, (int, float))
            or not 0 < duration_seconds <= threading.TIMEOUT_MAX
        ):
            raise ValueError("duration_seconds must be finite and positive")
        if (
            isinstance(prebuffer_seconds, bool)
            or not isinstance(prebuffer_seconds, (int, float))
            or not 0 <= prebuffer_seconds <= self.buffer_seconds
        ):
            raise ValueError(
                "prebuffer_seconds must be between zero and buffer_seconds"
            )
        if threading.current_thread() is self._thread:
            raise RuntimeError("save_video cannot block the preview producer")
        if self._stop_event.is_set():
            raise QuiiConnectionError("Recording requires an active preview")
        target = session_output_path(output_path, ".mp4")
        with self.server.recording(
            duration_seconds, prebuffer_seconds
        ) as frames:
            return write_recording(frames, target, self.data_dir)

    @property
    def talk_active(self) -> bool:
        """Experimental: whether PC audio or a PCM sender is active."""
        with self._lifecycle_lock:
            return self._talk is not None and self._talk.active

    @property
    def talk_error(self) -> BaseException | None:
        """Experimental: last talk failure; preview errors come from wait()."""
        with self._lifecycle_lock:
            return self._talk_error

    def start_talk(
        self,
        *,
        input_device: str | None = None,
        output_device: str | None = None,
    ) -> CameraConversationSession:
        """Experimental: start PC microphone/playback on this LAN preview.

        No second preview is opened. Only generic talk 65535 is added; the
        existing producer/parser remains the sole reader of video and sound.
        This call waits for talk/device readiness, then returns an active
        handle. Names select exact local devices; None uses OS defaults.
        Requires the optional audio extra. It is an explicit active operation,
        not an RTSP backchannel. Use headphones; echo cancellation is absent.

        Duplicate/parallel starts are rejected. stop_talk(), handle.close(),
        failure or parent close stop local audio and the talk socket. Talk
        failures do not close preview; inspect talk_error or handle.wait().
        Cloud mode and calls from the producer callback are not supported.
        """
        with self._lifecycle_lock:
            handle = CameraConversationSession(
                self._new_talk(require_ready=False),
                input_device=input_device,
                output_device=output_device,
                on_close=self._talk_finished,
            )
            self._talk_error = None
            self._talk = handle
        return handle._start()

    def start_talk_sender(self) -> CameraTalkSender:
        """Experimental: send application PCM on a ready LAN preview.

        Call wait_ready() first. Only the generic talk socket is added. Waits
        for negotiated G.711 and talk readiness, not incoming preview audio.
        No microphone, speaker or audio extra is needed. Use send_pcm() on
        the returned handle, then close it or call stop_talk().

        Raises:
            ConfigurationError: Not a LAN preview or missing credentials.
            QuiiConnectionError: Preview not ready, or talk handshake failed.
            RuntimeError: Another talk mode owns the session, or called
                from the preview producer.

        Losing preview stops the sender even if RTSP reconnects. A talk-only
        failure leaves preview running and is visible in talk_error.
        """
        with self._lifecycle_lock:
            handle = CameraTalkSender(
                self._new_talk(require_ready=True),
                on_close=self._talk_finished,
            )
            self._talk_error = None
            self._talk = handle
        return handle._start()

    def _new_talk(self, *, require_ready: bool) -> CameraTalkSession:
        """Validate and construct under the lifecycle lock; open outside it."""
        if self.connection_mode != "lan":
            raise ConfigurationError("Talk requires a LAN preview")
        if threading.current_thread() is self._thread:
            raise RuntimeError(
                "Talk cannot block the preview producer callback"
            )
        if (
            not self._started
            or self._closing
            or self._stop_event.is_set()
            or self._thread is None
            or not self._thread.is_alive()
            or (
                (require_ready or (self.reconnect and self._ready_announced))
                and (self._packet_stream is None or not self.ready)
            )
        ):
            raise QuiiConnectionError(
                "Talk requires an active preview session"
            )
        if self._talk is not None:
            raise RuntimeError("Talk is already active, starting or stopping")
        return CameraTalkSession(
            self.connector.create_lan_talk_session(), full_duplex=True
        )

    def stop_talk(self) -> None:
        """Experimental: stop either talk mode, not preview; safe to repeat."""
        with self._lifecycle_lock:
            handle = self._talk
        if handle is not None:
            handle.close()

    def _talk_finished(
        self, handle: CameraConversationSession | CameraTalkSender
    ) -> None:
        with self._lifecycle_lock:
            if self._talk is handle:
                self._talk_error = handle.error
                self._talk = None

    def _observe_frames(self, frames: list[dict[str, Any]]) -> None:
        # All frames completed by one message share an arrival timestamp.
        with self._lifecycle_lock:
            source = self._measurements.current
            if source is not None:
                source.observe(frames, time.monotonic())

    def _observe_audio_frame(self, frame: dict[str, Any]) -> None:
        """Fan out completed frames, never read or reassemble preview a second time."""
        with self._lifecycle_lock:
            handle = self._talk
        if isinstance(handle, CameraConversationSession):
            handle._talk._feed_preview_frame(frame)

    def start(self) -> "CameraRtspStream":
        """Start the RTSP server and background camera producer.

        Returns:
            This stream handle, allowing `Camera.serve_rtsp()` to return a
            started object directly.
        """
        with self._lifecycle_lock:
            if self._closing or (
                self._stop_event.is_set()
                and self._thread is not None
                and self._thread.is_alive()
            ):
                raise RuntimeError("RTSP producer is still stopping")
            if self._started:
                return self
            if self._talk is not None:
                raise RuntimeError("Talk is still stopping")
            self.status("Starting RTSP server")
            self._error = None
            self.server.start()
            self.assembler = self._new_assembler(
                wait_for_keyframe=self.connection_mode == "lan",
            )
            self._ready_announced = False
            self._measurements = RtspMeasurements(started_at=time.monotonic())
            self._stop_event.clear()
            self._thread = threading.Thread(
                target=self._run_preview_loop,
                name="quii-camera-rtsp-producer",
                daemon=True,
            )
            self._started = True
            try:
                self._thread.start()
            except BaseException:
                self._measurements.stopped_at = time.monotonic()
                self._started = False
                self._thread = None
                self.server.close()
                raise
        return self

    def wait(self, timeout: float | None = None) -> None:
        """Wait for the producer thread and re-raise producer errors.

        Args:
            timeout: Maximum seconds to wait. `None` waits indefinitely.

        Waiting remains interruptible with `Ctrl+C`, including on Windows.
        A timeout does not close the stream; use the context manager or `close`.

        Raises:
            BaseException: Re-raises the background producer error, if any.
        """
        with self._lifecycle_lock:
            thread = self._thread
        if thread is not None and thread is not threading.current_thread():
            deadline = (
                None if timeout is None else time.monotonic() + max(0, timeout)
            )
            # An indefinite join can defer SIGINT on Windows; poll without it.
            while thread.is_alive():
                interval = PRODUCER_WAIT_INTERVAL_SECONDS
                if deadline is not None:
                    interval = min(interval, deadline - time.monotonic())
                    if interval <= 0:
                        break
                time.sleep(interval)
        if self._error is not None:
            raise self._error

    def close(self) -> None:
        """
        Stop serving and request producer cancellation.

        An in-flight connection may finish at its own network timeout. Restart
        is rejected until that worker exits; no later playback stage is started.
        """
        with self._lifecycle_lock:
            if self._closing:
                return
            self._closing = True
            self._stop_event.set()
            self._started = False
            packet_stream, thread = self._packet_stream, self._thread
        try:
            try:
                self.stop_talk()
            finally:
                try:
                    if packet_stream is not None:
                        packet_stream.close()
                finally:
                    self.server.close()
        finally:
            if thread is not None and thread is not threading.current_thread():
                thread.join(timeout=PRODUCER_JOIN_TIMEOUT_SECONDS)
            with self._lifecycle_lock:
                if thread is None or not thread.is_alive():
                    self._thread = None
                self._closing = False

    def __enter__(self) -> "CameraRtspStream":
        """Start and return this stream when used as a context manager."""
        return self.start()

    def __exit__(self, exc_type: object, exc: object, tb: object) -> None:
        """Close the stream when leaving a context manager block."""
        self.close()

    def _run_preview_loop(self) -> None:
        try:
            if self._stop_event.is_set():
                return
            if self.connection_mode == "lan":
                self._run_lan_preview_with_reconnect()
                return
            self.status("Fetching runtime credentials")
            if self._stop_event.is_set():
                return
            credentials = self.connector.fetch_credentials()
            if self._stop_event.is_set():
                return
            self.status("Opening preview session")
            if self._stop_event.is_set():
                return
            with self.connector.open_preview(
                credentials=credentials
            ) as session:
                with self._lifecycle_lock:
                    if self._stop_event.is_set():
                        return
                    self._packet_stream = TunnelPacketStream(session.tunnel)
                self.status("Connected")
                self.emit(session.connection_summary())
                self.status("Starting live preview")
                setup_acked = session.start_live_preview(
                    setup_seq=LIVE_PREVIEW_SETUP_SEQ,
                    play_seq=LIVE_PREVIEW_PLAY_SEQ,
                    setup_timeout=LIVE_PREVIEW_SETUP_TIMEOUT_SECONDS,
                    stop_event=self._stop_event,
                )
                if self._stop_event.is_set():
                    return
                self.emit({"quii_setup_acked": setup_acked})
                self._receiving_media()
                self._consume_session_packets(session, credentials)
        except Exception as exc:
            if self._stop_event.is_set():
                return
            self._error = exc
            self.status(f"RTSP producer stopped: {exc}")
        finally:
            with self._lifecycle_lock:
                self._measurements.stopped_at = time.monotonic()
            try:
                self.stop_talk()
            except Exception as exc:
                if self._error is None and not self._stop_event.is_set():
                    self._error = exc
            finally:
                self.server.close()
                with self._lifecycle_lock:
                    self._packet_stream = None

    def _receiving_media(self) -> None:
        with self._lifecycle_lock:
            self._measurements.current = PreviewMeasurements(time.monotonic())
        self.status("Receiving media packets")

    def _consume_session_packets(self, session: Any, credentials: Any) -> None:
        processor = live_processor(
            self.preview_settings,
            self.data_dir,
            session.credentials.data_encode_key,
            self.emit,
            self._feed_assembler_message,
        )
        packet_stream = self._packet_stream
        if not isinstance(packet_stream, TunnelPacketStream):
            return
        while not self._stop_event.is_set():
            for packet in packet_stream.live_packets(
                duration=STREAM_PACKET_BATCH_SECONDS,
                timeout=STREAM_PACKET_TIMEOUT_SECONDS,
                keepalive_credentials=credentials,
            ):
                if self._stop_event.is_set():
                    break
                processor.process_packet(packet, phase="live")

    def _run_lan_preview_with_reconnect(self) -> None:
        attempt = 0
        while not self._stop_event.is_set():
            self._recovered_video_at = None
            try:
                self._run_lan_preview(recovering=attempt > 0)
                return
            except LanTcpTransportError as exc:
                if self._stop_event.is_set():
                    return
                if not self.reconnect or not self._ready_announced:
                    raise
                if (
                    self._recovered_video_at is not None
                    and self.server.last_video_at - self._recovered_video_at
                    >= LAN_RECONNECT_STABLE_SECONDS
                ):
                    attempt = 0
                if attempt == len(LAN_RECONNECT_DELAYS):
                    raise LanTcpTransportError(
                        "LAN RTSP reconnect attempts exhausted"
                    ) from exc
                self.server.suspend_media()
                with self._lifecycle_lock:
                    self._measurements.reset_source()
                    self.assembler = self._new_assembler(
                        wait_for_keyframe=True
                    )
                self.stop_talk()
                delay = LAN_RECONNECT_DELAYS[attempt]
                attempt += 1
                self.status(
                    f"LAN RTSP reconnecting ({attempt}/{len(LAN_RECONNECT_DELAYS)})"
                )
                if self._stop_event.wait(delay):
                    return

    def _run_lan_preview(self, *, recovering: bool) -> None:
        self.status("Opening LAN preview session")
        with self._lifecycle_lock:
            if self._stop_event.is_set():
                return
            if recovering:
                self._measurements.reconnect_attempts += 1
            session = self.connector.create_lan_session()
            self._packet_stream = session
        # Register before opening so close() can interrupt setup/receive too.
        try:
            with session:
                if self._stop_event.is_set():
                    return
                self.status("Connected")
                self._receiving_media()
                recovery_deadline = time.monotonic() + LAN_VIDEO_STALL_SECONDS
                while not self._stop_event.is_set():
                    deadline = None
                    read_timeout = STREAM_PACKET_TIMEOUT_SECONDS
                    if recovering or (self.reconnect and self.ready):
                        deadline = (
                            recovery_deadline
                            if recovering
                            else self.server.last_video_at
                            + LAN_VIDEO_STALL_SECONDS
                        )
                        read_timeout = min(
                            read_timeout, deadline - time.monotonic()
                        )
                        if read_timeout <= 0:
                            raise LanTcpTransportError(
                                "LAN RTSP timed out waiting for video"
                            )
                    try:
                        decoded = session.recv_message(timeout=read_timeout)
                    except TimeoutError:
                        continue
                    if deadline is not None and time.monotonic() >= deadline:
                        # Leave the expired deadline intact for the next iteration.
                        continue
                    self._feed_assembler_message(decoded)
                    if recovering and self._media_ready:
                        recovering = False
                        self._recovered_video_at = self.server.last_video_at
                        # Publish readiness and its count together for stats/close.
                        with self._lifecycle_lock:
                            if self._stop_event.is_set():
                                return
                            self.server.resume_media()
                            if not self.ready:
                                continue
                            self._measurements.reconnects += 1
                        self.status(f"LAN RTSP reconnected: {self.url}")
        finally:
            with self._lifecycle_lock:
                self._packet_stream = None

    def _feed_assembler_message(self, decoded: DecodedQuiiMessage) -> None:
        if self._stop_event.is_set():
            return
        self.assembler.feed_message(decoded)
        if self.ready:
            self._announce_ready_once()

    def _announce_ready_once(self) -> None:
        if self._ready_announced:
            return
        self._ready_announced = True
        self.status(f"RTSP stream ready: {self.url}")
