"""Application talk on a shared preview: in-memory transports and loopback."""

import threading
import time
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from quii_helper import (
    Camera,
    CameraTalkSender,
    QuiiConnectionError,
)
from quii_helper.camera.streaming import conversation, rtsp, talk
from quii_helper.media.audio.g711 import encode_g711
from quii_helper.protocols.tcp.live.session import LanTcpTransportError
from tests.camera.test_session_talk import IDR, Preview, running_preview
from tests.camera.test_talk_session import (
    FakeTalk,
    local_duplex_camera,
    wait_until,
)
from tests.media.audio.test_frames import audio_cpacket
from tests.protocols.tcp.test_lan_session import config
from tests.protocols.tcp.test_talk_session import reply, session_and_socket
from tests.streaming.test_h264_live import _cpacket

PCM = b"\xe8\x03" * 320


@pytest.mark.parametrize("audio", [False, True])
def test_sender_reuses_preview_without_devices_or_incoming_audio_gate(
    monkeypatch, audio
):
    with running_preview(monkeypatch, audio=audio, feed_audio=audio) as (
        stream,
        preview,
        backends,
        devices,
        camera,
    ):
        stream.wait_ready(1)
        reader, packer = stream._thread, stream.assembler.packer
        render = Mock(return_value=b"jpeg")
        monkeypatch.setattr(rtsp, "render_h264_jpeg", render)
        with stream.start_talk_sender() as sender:
            assert isinstance(sender, CameraTalkSender)
            assert (
                sender.active
                and stream.talk_active
                and stream.stats["talk_active"]
            )
            assert sender.codec == 4 and sender.error is None
            (backend,) = backends
            if not audio:
                # Unsupported incoming audio must not poison outgoing PCM.
                preview.push(audio_cpacket(codec=9))
            assert stream.snapshot_bytes(timeout_seconds=1) == b"jpeg"
            for invalid in (b"", PCM[:-1], PCM * 26, bytearray(PCM)):
                with pytest.raises(ValueError, match="640"):
                    sender.send_pcm(invalid)
            assert not backend.sent
            sender.send_pcm(PCM * 2)
            sender.send_pcm(PCM)
            assert [data for _, data in backend.sent] == [
                encode_g711(PCM, 4)
            ] * 3
            assert not backend.requests and not devices
            assert (
                stream._thread is reader and stream.assembler.packer is packer
            )
            camera.connector.create_lan_talk_session.assert_called_once_with()
        assert not sender.active and not stream.talk_active
        assert backend.closed.is_set() and not preview.closed.is_set()
        assert stream.talk_error is None and stream.ready
        with pytest.raises(QuiiConnectionError, match="closed"):
            sender.send_pcm(PCM)


def test_sender_paces_across_batches_but_resets_after_stall(monkeypatch):
    clock = SimpleNamespace(perf_counter=Mock(return_value=10.0))
    monkeypatch.setattr(talk, "time", clock)
    backend = FakeTalk()
    session = talk.CameraTalkSession(backend, full_duplex=True)
    session._sender_deadline = 0.0
    session._batch = talk._SendBatch(PCM)
    session._advance_send()
    assert session._batch.next_send == pytest.approx(10.04)
    clock.perf_counter.return_value = 10.035
    session._advance_send()
    assert session._batch is not None  # Last frame still playing.
    clock.perf_counter.return_value = 10.047
    session._advance_send()
    assert session._batch is None
    session._batch = talk._SendBatch(PCM * 3)
    session._advance_send()
    assert session._batch.next_send == pytest.approx(10.08)
    clock.perf_counter.return_value = 12.0
    session._advance_send()
    session._advance_send()
    assert len(backend.sent) == 3
    assert session._batch.next_send == pytest.approx(12.04)


def test_send_deadline_closes_only_sender_and_reports_failure(monkeypatch):
    with running_preview(monkeypatch, feed_audio=False) as (
        stream,
        preview,
        backends,
        _,
        _,
    ):
        stream.wait_ready(1)
        sender = stream.start_talk_sender()
        backends[0].receive_pending = True
        ticks = iter([0.0])
        clock = SimpleNamespace(
            monotonic=lambda: next(ticks, 100.0),
            perf_counter=time.perf_counter,
        )
        monkeypatch.setattr(talk, "time", clock)
        with pytest.raises(
            QuiiConnectionError, match="send deadline"
        ) as error:
            sender.send_pcm(PCM)
        assert sender.error is stream.talk_error is error.value
        assert not sender.active and not backends[0].sent
        assert backends[0].closed.is_set() and not preview.closed.is_set()


def test_sender_and_desktop_share_a_slot_and_stale_handle_is_harmless(
    monkeypatch,
):
    with running_preview(monkeypatch) as (stream, _, backends, devices, _):
        stream.wait_ready(1)
        sender = stream.start_talk_sender()
        for start in (stream.start_talk, stream.start_talk_sender):
            with pytest.raises(RuntimeError, match="already"):
                start()
        assert not devices and len(backends) == 1
        stream.stop_talk()
        stream.stop_talk()
        with stream.start_talk() as pc:
            sender.close()
            with pytest.raises(RuntimeError, match="already"):
                stream.start_talk_sender()
            assert pc.active and stream.talk_active
        assert len(backends) == 2 and len(devices) == 1


@pytest.mark.parametrize(
    "responses,match",
    [
        ([reply(0x0B, mask=0x10)], "G.711"),
        ([reply(0x0B), reply(0x0C, status=3)], "status 3"),
        ([reply(0x0B), reply(0x0D, status=8)], "status 8"),
        ([reply(0x0B), reply(0x0C), TimeoutError()], "startup failed"),
    ],
)
def test_handshake_failure_never_enables_sending(
    monkeypatch, responses, match
):
    with running_preview(monkeypatch, feed_audio=False) as (
        stream,
        preview,
        _,
        devices,
        camera,
    ):
        stream.wait_ready(1)
        backend, sock = session_and_socket(responses=responses)
        factory = Mock(return_value=backend)
        monkeypatch.setattr(
            camera.connector, "create_lan_talk_session", factory
        )
        with pytest.raises(QuiiConnectionError, match=match) as error:
            stream.start_talk_sender()
        assert stream.talk_error is error.value
        assert sock.closed and not stream.talk_active and stream._talk is None
        assert stream.ready and not preview.closed.is_set() and not devices
        factory.assert_called_once_with()


@pytest.mark.parametrize("idle", [False, True])
def test_failure_releases_slot_without_replaying_pcm(monkeypatch, idle):
    with running_preview(monkeypatch, feed_audio=False) as (
        stream,
        _,
        backends,
        devices,
        _,
    ):
        stream.wait_ready(1)
        sender = stream.start_talk_sender()
        failure = QuiiConnectionError("talk disconnected")
        if idle:
            backends[0].push(failure)
        else:
            backends[0].failure = failure
            with pytest.raises(QuiiConnectionError, match="disconnected"):
                sender.send_pcm(PCM * 2)
        wait_until(lambda: stream.talk_error is failure)
        assert not sender.active and sender.error is failure and stream.ready
        with pytest.raises(QuiiConnectionError, match="disconnected"):
            sender.send_pcm(PCM)
        assert len(backends) == 1 and backends[0].closed.is_set()
        with stream.start_talk_sender() as fresh:
            assert stream.talk_error is None and fresh.active
            assert not backends[1].sent and not devices


@pytest.mark.parametrize("stage", ["open", "send"])
def test_stop_interrupts_handshake_or_send_and_discards_queue(
    monkeypatch, stage
):
    with running_preview(monkeypatch, feed_audio=False) as (
        stream,
        preview,
        backends,
        devices,
        _,
    ):
        entered = threading.Event()

        def block(backend, *args):
            entered.set()
            assert backend.closed.wait(2)
            raise QuiiConnectionError("cancelled")

        monkeypatch.setattr(
            FakeTalk, "open" if stage == "open" else "send_audio", block
        )
        stream.wait_ready(1)
        with ThreadPoolExecutor(max_workers=1) as pool:
            if stage == "open":
                task = pool.submit(stream.start_talk_sender)
            else:
                sender = stream.start_talk_sender()
                task = pool.submit(sender.send_pcm, PCM * 25)
            assert entered.wait(1)
            if stage == "send":
                with pytest.raises(RuntimeError, match="one PCM producer"):
                    sender.send_pcm(PCM)
            with pytest.raises(RuntimeError, match="already"):
                stream.start_talk()
            stream.stop_talk()
            with pytest.raises(QuiiConnectionError):
                task.result(timeout=1)
        assert not stream.talk_active and stream.talk_error is None
        assert not devices and not preview.closed.is_set()
        assert backends[0].closed.is_set() and not backends[0].sent


def test_sender_requires_ready_lan_and_never_resumes_after_reconnect(
    monkeypatch,
):
    first, second = Preview(), Preview()
    camera = Camera(config=config())
    create = Mock(side_effect=[first, second])
    talk = FakeTalk()
    factory = Mock(return_value=talk)
    monkeypatch.setattr(camera.connector, "create_lan_session", create)
    monkeypatch.setattr(camera.connector, "create_lan_talk_session", factory)
    monkeypatch.setattr(rtsp, "LAN_RECONNECT_DELAYS", (0,))
    with camera.serve_rtsp(port=0, reconnect=True) as stream:
        with pytest.raises(QuiiConnectionError, match="active preview"):
            stream.start_talk_sender()
        factory.assert_not_called()
        first.push(_cpacket(IDR))
        stream.wait_ready(1)
        sender = stream.start_talk_sender()
        first.push(LanTcpTransportError("interrupted"))
        wait_until(lambda: second.opened)
        assert not sender.active and talk.closed.is_set()
        with pytest.raises(QuiiConnectionError, match="active preview"):
            stream.start_talk_sender()
        second.push(_cpacket(IDR))
        stream.wait_ready(1)
        assert not stream.talk_active
        with pytest.raises(QuiiConnectionError, match="closed"):
            sender.send_pcm(PCM)
        factory.assert_called_once_with()
        assert not talk.sent and create.call_count == 2


@pytest.mark.parametrize("codec", [4, 5])
@pytest.mark.parametrize("full_packet", [False, True])
def test_loopback_sender_negotiates_and_keeps_idle_socket_alive(
    monkeypatch, codec, full_packet
):
    monkeypatch.setattr(rtsp, "STREAM_PACKET_TIMEOUT_SECONDS", 0.02)
    monkeypatch.setattr(
        conversation, "open_duplex_device", Mock(side_effect=AssertionError)
    )
    with local_duplex_camera(
        codec=codec,
        full_packet=full_packet,
        panel=2,
        stream=2,
        periodic_preview=True,
    ) as (port, sent, preview_closed, talk_closed):
        camera = Camera(
            config=config(
                stream_port=port,
                channel=2,
                stream=2,
                connect_timeout=1,
                live_keepalive_interval=0.03,
            )
        )
        with camera.serve_rtsp(port=0) as session:
            session.wait_ready(2)
            sender = session.start_talk_sender()
            assert sender.codec == codec
            wait_until(lambda: any(header[0] == 0 for header, _ in sent))
            sender.send_pcm(PCM)
            wait_until(lambda: any(header[0] == 0xA2 for header, _ in sent))
            assert not preview_closed.is_set() and not talk_closed.is_set()
        assert not sender.active and not sender._talk._worker.is_alive()
        assert preview_closed.wait(1) and talk_closed.wait(1)
        assert [h[0] for h, _ in sent if h[0]] == [0x0B, 0x0C, 0x0D, 0xA2]
        assert sent[0][0][13:15] == b"\xff\xff"
        (body,) = [b for h, b in sent if h[0] == 0xA2]
        assert len(body) == 320 + (20 if full_packet else 8)
        assert body.endswith(encode_g711(PCM, codec))
