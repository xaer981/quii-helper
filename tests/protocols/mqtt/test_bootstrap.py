import json
import queue
from types import SimpleNamespace
from unittest.mock import Mock, call

import pytest

from quii_helper import AutonomousConfig
from quii_helper.direct import p2p_mqtt
from quii_helper.protocols.mqtt import bootstrap
from quii_helper.protocols.p2p.models import P2PConnectRequest


@pytest.fixture
def session(monkeypatch, tmp_path):
    client = Mock()
    monkeypatch.setattr(bootstrap.mqtt, "Client", Mock(return_value=client))
    monkeypatch.setattr(
        bootstrap,
        "decode_ust_mqtt_credentials",
        lambda *a, **kw: ("test", "pw"),
    )
    config = AutonomousConfig(
        client_id="app",
        device_id="cam",
        assets_dir=tmp_path,
        ust_address="mqtts://broker.example:8883?subtopic=another&subtopic2=app/ust/json",
        mqtt_timeout=0.2,
        preconnect_settle_delay=0,
    )
    return bootstrap.MqttP2PBootstrap(config), client


def deliver(client, payload):
    message = SimpleNamespace(
        topic="app/ust/json",
        payload=(
            payload
            if isinstance(payload, bytes)
            else json.dumps(payload).encode()
        ),
    )
    client.on_message(client, None, message)


def test_bootstrap_round_trip_and_teardown(session, monkeypatch):
    mqtt, client = session
    monkeypatch.setattr(p2p_mqtt, "time", SimpleNamespace(sleep=Mock()))
    client.loop_start.side_effect = lambda: client.on_connect(
        client, None, None, SimpleNamespace(is_failure=False), None
    )
    replies = {
        "register": {},
        "sub-device-state": {"state-s": {"aonline": ["cam"]}},
        "p2pconnect": {
            "devid": "cam",
            "session-flag": "current",
            "loc-ip": ["10.0.0.2"],
            "loc-udpport": 6000,
        },
    }
    sent = []

    def publish(topic, data, qos):
        assert topic == "app/ust/json/app" and qos == 0
        command = json.loads(data)["header"]["command"]
        sent.append(command)
        if command in replies:
            deliver(
                client,
                {"header": {"command": command}, "content": replies[command]},
            )

    client.publish.side_effect = publish
    request = P2PConnectRequest("app", 1, "test", 2, "cam", "current", 42, -1)
    response = p2p_mqtt.run_mqtt_p2pconnect_attempt(
        mqtt,
        config=mqtt.config,
        request=request,
        session_flag="current",
        public_ip="192.0.2.1",
        public_udp_port=6000,
        local_ips=["10.0.0.3"],
        local_udp_port=7000,
        attempt_index=0,
    )
    assert response.local_ips == ["10.0.0.2"]
    assert client.subscribe.call_args_list == [
        call("app/ust/json"),
        call("another"),
    ]
    client.connect.assert_called_once_with(
        "broker.example", 8883, keepalive=30
    )
    client.username_pw_set.assert_called_once_with("test", "pw")
    assert sent == [
        "unregister",
        "register",
        "sub-device-state",
        "p2pconnect",
        "update-netinfo",
    ]
    client.on_disconnect(client, None, None, None, None)
    assert not mqtt._connected.is_set()
    mqtt.close()
    assert client.method_calls[-2:] == [call.loop_stop(), call.disconnect()]


def test_refused_connection_does_not_subscribe_or_publish(session):
    mqtt, client = session
    mqtt.config.mqtt_timeout = 0
    client.on_connect(
        client, None, None, SimpleNamespace(is_failure=True), None
    )
    with pytest.raises(TimeoutError, match="MQTT connect"):
        mqtt.connect()
    client.subscribe.assert_not_called()
    client.publish.assert_not_called()
    client.loop_stop.side_effect = RuntimeError("loop stopped")
    with pytest.raises(RuntimeError, match="loop stopped"):
        mqtt.close()
    client.disconnect.assert_called_once()


def test_only_json_objects_are_queued_and_collected_in_order(
    session, monkeypatch
):
    mqtt, client = session
    for junk in (b"not-json", b"[]", b"null"):
        deliver(client, junk)
    payload = {
        "header": {"command": "sub-device-state"},
        "content": {"devices": ["cam"]},
    }
    deliver(client, payload)
    assert mqtt.wait_for_sub_device_state(1).device_ids == ["cam"]
    deliver(client, {"one": 1})
    deliver(client, {"two": 2})
    messages = mqtt._all_messages
    monkeypatch.setattr(
        messages,
        "get",
        Mock(
            side_effect=[
                messages.get_nowait(),
                messages.get_nowait(),
                queue.Empty,
            ]
        ),
    )
    assert mqtt.collect_messages(1) == [
        ("app/ust/json", {"one": 1}),
        ("app/ust/json", {"two": 2}),
    ]
