"""A firmware rejection is data; ambiguous XML or JSON is not success."""

import json

import pytest

from quii_helper import Camera, QuiiConnectionError
from quii_helper.device.cgi.parser import parse_cgi_response
from quii_helper.device.http import transport
from quii_helper.device.json_cgi.parser import parse_json_cgi_response


@pytest.mark.parametrize(
    "xml",
    [
        "not XML",
        "<envelope/>",
        "<other><body><error>0</error></body></other>",
        "<envelope><body><error>0</error></body><body/></envelope>",
        "<envelope><body/></envelope>",
        "<envelope><body><error/></body></envelope>",
        "<envelope><body><error>  </error></body></envelope>",
        "<envelope><body><error>bad</error></body></envelope>",
        "<envelope><body><error>0_0</error></body></envelope>",
        "<envelope><body><error>0</error><error>-1</error></body></envelope>",
        "<envelope><body><error>0<child/></error></body></envelope>",
    ],
)
def test_invalid_status_rejected_by_parser_and_camera(xml, monkeypatch):
    with pytest.raises(QuiiConnectionError):
        parse_cgi_response("get.product.info", xml)
    monkeypatch.setattr(
        transport, "_post_cgi_xml", lambda *a, **kw: xml.encode()
    )
    with pytest.raises(QuiiConnectionError):
        Camera(device_host="192.0.2.10", auth_code="test").get_product_info()


@pytest.mark.parametrize("code", ["0", " -8 ", "+15"])
def test_preserves_numeric_device_status(code, monkeypatch):
    xml = f"<envelope><body><error>{code}</error></body></envelope>"
    monkeypatch.setattr(
        transport, "_post_cgi_xml", lambda *a, **kw: xml.encode()
    )
    camera = Camera(device_host="192.0.2.10", auth_code="test")
    assert camera.get_product_info().error == int(code)


@pytest.mark.parametrize(
    "value",
    [False, True, 0.0, -0.5, None, [], {}, "", "0_0", "０", "private-marker"],
)
def test_invalid_json_status_is_never_success(monkeypatch, value):
    raw = {"body": {"error": value}}
    with pytest.raises(QuiiConnectionError):
        parse_json_cgi_response("test", raw)
    monkeypatch.setattr(
        transport, "_post_cgi_json", lambda *a, **kw: json.dumps(raw).encode()
    )
    with pytest.raises(QuiiConnectionError) as caught:
        Camera(
            device_host="192.0.2.10", auth_code="test"
        ).get_audio_volume_info()
    assert "private-marker" not in str(caught.value)


@pytest.mark.parametrize(
    "data",
    [
        b"invalid",
        b"[]",
        b"{}",
        b'{"body":null}',
        b'{"body":{}}',
        b'{"body":{"error":-8,"error":0}}',
        b'{"body":{"error":-8},"body":{"error":0}}',
    ],
)
def test_malformed_json_cgi_reply(monkeypatch, data):
    monkeypatch.setattr(transport, "_post_cgi_json", lambda *a, **kw: data)
    with pytest.raises(QuiiConnectionError):
        Camera(
            device_host="192.0.2.10", auth_code="test"
        ).get_audio_volume_info()


@pytest.mark.parametrize("code", [0, -8, "0", " -8 ", "+15"])
def test_preserves_numeric_json_status(monkeypatch, code):
    raw = {"body": {"error": code, "content": {}}}
    monkeypatch.setattr(
        transport, "_post_cgi_json", lambda *a, **kw: json.dumps(raw).encode()
    )
    info = Camera(
        device_host="192.0.2.10", auth_code="test"
    ).get_audio_volume_info()
    assert info.error == int(code)
    assert info.raw.raw == raw
