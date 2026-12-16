from unittest.mock import Mock

import pytest

from quii_helper import AutonomousConfig, Camera, CameraDeviceRecordFileInfo
from quii_helper.cloud.services.config_apply import apply_discovered_services
from quii_helper.config import (
    RuntimeCredentials,
    ServiceEntry,
    ServiceQueryResponse,
)
from quii_helper.device.http import transport
from quii_helper.device.probes import flow
from quii_helper.direct import p2p_mqtt
from quii_helper.protocols.p2p.models.response import ParsedSubDeviceState
from quii_helper.protocols.tcp.probes.candidates import (
    QuiiCredentialCandidate,
    QuiiStreamCombo,
)
from quii_helper.protocols.tcp.probes.config_summary import (
    build_tcp_probe_config_summary,
)
from quii_helper.support.redaction import (
    REDACTED,
    redact_json_text,
    redact_mapping,
    redact_xml_text,
)


def test_stream_key_hidden_in_debug_and_repr_not_in_api(monkeypatch):
    xml = (
        b"<envelope><body><error>0</error><content><key>secret-value</key>"
        b"<tdc>secret-time</tdc></content></body></envelope>"
    )
    logger = Mock()
    monkeypatch.setattr(transport, "logger", logger)
    monkeypatch.setattr(transport, "_post_cgi_xml", Mock(return_value=xml))
    camera = Camera(
        AutonomousConfig(device_host="192.0.2.10", auth_code="test")
    )
    info = camera.get_stream_key_info(debug=True)
    assert info.key == "secret-value"
    assert info.raw.raw_xml == xml.decode()
    output = str(logger.debug.call_args_list)
    assert REDACTED in output
    assert "secret-" not in output + repr(info) + repr(info.raw)


def test_mqtt_online_diagnostics_hide_user_keys(monkeypatch):
    state = ParsedSubDeviceState(
        usrkey="secret-key", raw={"usrkey": "secret-raw"}
    )
    mqtt = Mock()
    mqtt.wait_for_device_online.return_value = state
    logger = Mock()
    monkeypatch.setattr(p2p_mqtt, "logger", logger)
    p2p_mqtt.wait_for_device_online(mqtt, config=AutonomousConfig())
    logger.debug.assert_called_once()
    assert "secret-" not in str(logger.debug.call_args_list) + repr(state)
    assert state.usrkey == "secret-key"
    assert "secret-" not in redact_json_text(
        '{"usrkey":"secret-key","pwd":"secret-pwd","usr":"secret-id","uri":"secret-uri"}'
    )


def test_discovery_and_archive_keep_private_fields_out_of_repr():
    entry = ServiceEntry(
        "p2papp",
        0,
        1,
        "mqtts://example.invalid:8883",
        param="password=secret-param",
    )
    services = ServiceQueryResponse(
        0, 0, 0, 0, 0, 0, [entry, ServiceEntry("natcheck", 0, 1, "test")]
    )
    config = AutonomousConfig(
        session_flag_server_ip="192.0.2.10", cloud_account="secret-account"
    )
    apply_discovered_services(config, services)
    assert "secret-param" in config.ust_address
    record = CameraDeviceRecordFileInfo(
        url="secret-url", raw={"key": "secret-key"}
    )
    assert "secret-" not in repr(config) + repr(services) + repr(record)
    assert record.raw["key"] == "secret-key"


def test_diagnostics_do_not_log_the_key_or_embed_real_passwords(monkeypatch):
    log = Mock()
    monkeypatch.setattr(flow, "logger", log)
    monkeypatch.setattr(
        flow, "request_streamkey", Mock(return_value={"key": "secret-key"})
    )
    assert flow.try_mode("test")
    assert "secret-key" not in str(log.mock_calls)
    candidate = QuiiCredentialCandidate("test", "secret-password", "test")
    summary = build_tcp_probe_config_summary(
        token_result={"data_encode_key": "secret-key"},
        probe_host="192.0.2.10",
        probe_port=34567,
        combo_candidates=[QuiiStreamCombo(1, 2, False, "/live")],
        credential_candidates=[candidate],
    )
    assert REDACTED in summary["example_url"]
    assert "secret-" not in repr(summary) + repr(candidate)


@pytest.mark.parametrize(
    "redact,body",
    [
        (redact_xml_text, "<key>secret-value"),
        (redact_xml_text, "<safe/>secret-tail"),
        (
            redact_xml_text,
            '<?xml version="1.0"?><a:key xmlns:a="urn:xml">secret-key</a:key>',
        ),
        (
            redact_xml_text,
            '<item key="secret-attr"><authCode>secret-code</authCode></item>',
        ),
        (redact_json_text, '{"key":"secret-unfinished'),
        (
            redact_json_text,
            '{"nested":[{"key":"secret-key","streamKey":"secret-code"}]}',
        ),
    ],
)
def test_debug_does_not_echo_nested_or_broken_data(redact, body):
    output = redact(body)
    assert "secret-" not in output
    assert REDACTED in output


class RedactionTests:
    def test_runtime_credentials_repr_hides_keys_and_raw_response(
        self,
    ) -> None:
        credentials = RuntimeCredentials(
            session_id="test-session-secret",
            dynamic_password="test-dynamic-secret",
            data_encode_key="test-media-secret",
            auth_code="test-auth-secret",
            transparent_basedata="test-opaque-secret",
            raw={"token": "test-raw-secret"},
        )
        assert "secret" not in repr(credentials)
        assert credentials.session_id == "test-session-secret"
        assert credentials.raw["token"] == "test-raw-secret"

    def test_redacts_alarm_sessions_and_private_resource_urls(self) -> None:
        redacted = redact_xml_text(
            "<header><session>private-session</session></header>"
            "<content><recordresurl>private-video</recordresurl>"
            "<recordsubresurl>private-image</recordsubresurl></content>"
        )
        assert "private-session" not in redacted
        assert "private-video" not in redacted
        assert "private-image" not in redacted
        assert redacted.count(REDACTED) == 3

    def test_redact_mapping_masks_sensitive_keys(self) -> None:
        assert redact_mapping(
            {
                "Cookie": "session=secret",
                "Content-Type": "application/xml",
                "Set-Cookie": "sid=secret",
                "X-Auth-Token": "token",
                "password": "secret",
            }
        ) == {
            "Cookie": REDACTED,
            "Content-Type": "application/xml",
            "Set-Cookie": REDACTED,
            "X-Auth-Token": REDACTED,
            "password": REDACTED,
        }

    def test_redact_xml_text_masks_sensitive_elements(self) -> None:
        redacted = redact_xml_text(
            "<content>"
            "<account>user@example.com</account>"
            "<password>secret</password>"
            "<dynamic-password>dyn</dynamic-password>"
            "<token>token</token>"
            "<safe>visible</safe>"
            "</content>"
        )

        assert "user@example.com" not in redacted
        assert "secret" not in redacted
        assert "<dynamic-password>[REDACTED]</dynamic-password>" in redacted
        assert "token</token>" not in redacted
        assert "<safe>visible</safe>" in redacted
