import random
import socket
from unittest.mock import Mock

import pytest

from quii_helper.protocols.p2p.handshake import active
from quii_helper.protocols.p2p.models import P2PConnectResponse
from quii_helper.protocols.p2p.probing.udp_probe import run_udp_probe
from quii_helper.protocols.p2p.transport.packets import (
    build_p2p_transport_packet,
    parse_p2p_transport_frame,
)

PEER = ("10.0.0.7", 6000)
HINT = ("100.64.0.2", 9000)


@pytest.fixture
def sock():
    udp = Mock(spec=socket.socket, family=socket.AF_INET)
    udp.getsockname.return_value = ("0.0.0.0", 5000)
    return udp


def frame(peer=PEER, *, flag="current", seq=1, request=False):
    return (
        build_p2p_transport_packet(
            session_flag=flag,
            seq=seq,
            local_udp_port=5000,
            remote_ip=peer[0],
            remote_port=peer[1],
            tail_code=200,
            packet_type_flag=0 if request else 1,
            rand16=123,
        ),
        peer,
    )


def probe(sock, response=None, attempts=3):
    return run_udp_probe(
        sock=sock,
        response=response
        or P2PConnectResponse(
            local_ips=[PEER[0]],
            local_udp_port=PEER[1],
            public_ip=HINT[0],
            public_udp_port=HINT[1],
        ),
        request_session_id=7,
        target_session_flag="current",
        ust_test_address="",
        timeout=0.25,
        rng=random.Random(1),
        attempts_per_target=attempts,
    )


def test_udp_probe_skips_noise_and_replies_for_other_sessions(sock):
    sock.recvfrom.side_effect = [(b"noise", PEER), frame(flag="old"), frame()]
    result = probe(sock)
    assert (result.address, result.port) == PEER
    assert result.session_flag == "current"
    assert [c.args[1] for c in sock.sendto.call_args_list] == [PEER] * 3


def test_probe_falls_back_to_public_then_keeps_best_response(sock):
    response = P2PConnectResponse(
        local_ips=[PEER[0]],
        local_udp_port=PEER[1],
        public_ip=HINT[0],
        public_udp_port=HINT[1],
        utd_public_ip="100.64.0.3",
        utd_public_udp_port=7000,
    )
    sock.recvfrom.side_effect = [TimeoutError, frame(HINT), frame()]
    assert probe(sock, response, attempts=1).address == PEER[0]
    sent = sock.sendto.call_args_list
    assert [item.args[1] for item in sent] == [
        PEER,
        HINT,
        ("100.64.0.3", 7000),
    ]
    assert [parse_p2p_transport_frame(c.args[0]).seq for c in sent] == [
        0,
        1,
        2,
    ]


def test_udp_returns_public_when_no_lan_response(sock):
    sock.recvfrom.side_effect = [frame(request=True), frame(HINT)]
    assert probe(sock, attempts=1).address == HINT[0]


def test_empty_endpoint_is_not_a_valid_udp_response(sock):
    sock.recvfrom.side_effect = [frame(("", 0)), frame(HINT)]
    assert probe(sock, attempts=1).address == HINT[0]


def test_no_targets_or_exhausted_attempts(sock):
    with pytest.raises(RuntimeError, match="no p2p test targets"):
        probe(sock, P2PConnectResponse())
    sock.sendto.assert_not_called()
    sock.recvfrom.side_effect = TimeoutError
    with pytest.raises(TimeoutError, match="no successful"):
        probe(sock, attempts=2)
    assert sock.sendto.call_count == 4


def handshake(sock, hint=None):
    return active.run_p2p_active_handshake(
        sock=sock,
        session_flag="current",
        timeout=1.25,
        rng=random.Random(1),
        peer_hint=hint,
    )


def test_active_acks_only_matching_requests_and_sends_one_pair(sock):
    sock.recvfrom.side_effect = [
        (b"short", PEER),
        frame(request=True, flag="old"),
        frame(),
        frame(request=True, seq=5),
        frame(request=True, seq=9),
    ]
    peer, requests = handshake(sock, HINT)
    assert peer == PEER
    assert [req.seq for req in requests] == [5, 9]
    sent = [
        parse_p2p_transport_frame(c.args[0])
        for c in sock.sendto.call_args_list
    ]
    assert [f.seq for f in sent if f.is_response] == [5, 9]
    assert [f.tail_code for f in sent if f.is_request] == [200, 102]
    assert all(c.args[1] == PEER for c in sock.sendto.call_args_list)


@pytest.mark.parametrize("hint", [None, HINT])
def test_silent_active_handshake_obeys_deadline(sock, hint, monkeypatch):
    clock = Mock(now=0.0)
    clock.time = clock.monotonic = lambda: clock.now
    monkeypatch.setattr(active, "time", clock)

    def timeout(size):
        clock.now += sock.settimeout.call_args.args[0]
        raise TimeoutError

    sock.recvfrom.side_effect = timeout
    if hint:
        assert handshake(sock, hint) == (hint, [])
        assert [c.args[1] for c in sock.sendto.call_args_list] == [hint, hint]
    else:
        with pytest.raises(TimeoutError, match="no inbound"):
            handshake(sock)
        sock.sendto.assert_not_called()
    assert clock.now == 1.25
