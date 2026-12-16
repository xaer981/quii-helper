import queue
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from quii_helper import AutonomousConfig
from quii_helper.protocols.mqtt import waiters


@pytest.fixture
def waiter(monkeypatch):
    clock = SimpleNamespace(now=0.0)
    clock.time = clock.monotonic = lambda: clock.now
    monkeypatch.setattr(waiters, "time", clock)

    def empty(timeout):
        assert timeout > 0
        clock.now += timeout
        raise queue.Empty

    return waiters.MqttBootstrapWaiter(
        config=AutonomousConfig(device_id="cam"),
        messages=Mock(get=Mock(side_effect=empty)),
        all_messages=Mock(get=Mock(side_effect=empty)),
        publish_sub_device_state=Mock(),
    )


def test_ignores_invalid_headers_and_other_commands(waiter):
    expected = ("topic", {"header": {"command": "register"}})
    waiter._all_messages.get.side_effect = [
        ("other", {"header": "invalid"}),
        ("other", {"header": {"command": "unregister"}}),
        expected,
    ]
    assert waiter.wait_for_command("register", 1) == expected


@pytest.mark.parametrize(
    "reply",
    [
        {"devid": "cam", "session-flag": "current"},
        {"session-flag": "current"},
        {"devid": "cam"},
    ],
)
def test_connect_skips_conflicting_or_unrelated_responses(waiter, reply):
    waiter._messages.get.side_effect = [
        {"content": {"nettype": "malformed"}},
        {
            "header": {"command": "sub-device-state"},
            "content": {"devid": "cam"},
        },
        {"content": {"session-flag": "old", "devid": "cam"}},
        {"content": {"session-flag": "current", "devid": "other"}},
        {"content": {"resp-session-id": 123, **reply}},
    ]
    assert (
        waiter.wait_p2pconnect_response("current", 1).response_session_id
        == 123
    )


def test_empty_waits_do_not_extend_short_deadlines(waiter):
    with pytest.raises(TimeoutError, match="p2pconnect"):
        waiter.wait_p2pconnect_response("current", 0.02)
    waiter._messages.get.assert_called_once_with(timeout=pytest.approx(0.02))
    with pytest.raises(TimeoutError, match="register"):
        waiter.wait_for_command("register", 0.02)
    waiter._all_messages.get.assert_called_once_with(
        timeout=pytest.approx(0.02)
    )
    assert waiter.collect_messages(0.01) == []
    assert waiter._all_messages.get.call_args.kwargs[
        "timeout"
    ] == pytest.approx(0.01)


@pytest.mark.parametrize("offline", [False, True])
def test_offline_and_no_reply_stop_at_same_budget(waiter, offline):
    if offline:
        empty = waiter._all_messages.get.side_effect

        def first_response(timeout):
            waiter._all_messages.get.side_effect = empty
            return "state", {
                "header": {"command": "sub-device-state"},
                "content": {"state-s": {"aoffline": ["cam"]}},
            }

        waiter._all_messages.get.side_effect = first_response
    reason = "did not transition" if offline else "timed out waiting"
    with pytest.raises(TimeoutError, match=reason):
        waiter.wait_for_device_online("cam", timeout=2.5, retry_interval=1)
    assert waiter._publish_sub_device_state.call_count == 3
    assert waiters.time.monotonic() == 2.5


def test_online_after_a_retry(waiter):
    def receive(timeout):
        if waiter._publish_sub_device_state.call_count == 1:
            waiters.time.now += timeout
            raise queue.Empty
        return "state", {
            "header": {"command": "sub-device-state"},
            "content": {"state-s": {"aonline": ["cam"]}},
        }

    waiter._all_messages.get.side_effect = receive
    state = waiter.wait_for_device_online("cam", timeout=3, retry_interval=1)
    assert state.online == ["cam"]
    assert waiter._publish_sub_device_state.call_count == 2


def test_invalid_retry_interval_does_not_spin(waiter):
    with pytest.raises(ValueError, match="retry_interval"):
        waiter.wait_for_device_online("cam", timeout=1, retry_interval=0)
    waiter._publish_sub_device_state.assert_not_called()


def test_slow_state_publish_uses_up_the_budget(waiter):
    waiter._publish_sub_device_state.side_effect = lambda: setattr(
        waiters.time, "now", 2
    )
    with pytest.raises(TimeoutError):
        waiter.wait_for_device_online("cam", timeout=1, retry_interval=2)
    waiter._all_messages.get.assert_not_called()
