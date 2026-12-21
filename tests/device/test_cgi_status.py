"""A firmware rejection is data; ambiguous XML or JSON is not success."""

import json
from dataclasses import FrozenInstanceError, asdict, fields, is_dataclass

import pytest

import quii_helper
from quii_helper import Camera, DeviceErrorInfo, QuiiConnectionError
from quii_helper.device.cgi.parser import parse_cgi_response
from quii_helper.device.http import transport
from quii_helper.device.json_cgi.parser import parse_json_cgi_response


def test_all_public_device_status_models_share_computed_properties():
    properties = {"success", "error_info"}
    for name in quii_helper.__all__:
        model = getattr(quii_helper, name)
        if not is_dataclass(model):
            continue
        names = {field.name for field in fields(model)}
        if "error" in names:
            assert properties.isdisjoint(names), name
            for attr in properties:
                assert isinstance(getattr(model, attr), property), name


def test_device_error_info_is_immutable_and_preserves_result_shape():
    result = quii_helper.CameraDeviceWifiListInfo(error=-8)
    error = result.error_info
    assert error == DeviceErrorInfo(
        -8, "CGI_ERROR_ACCOUNT_INACTIVE", "Account is inactive."
    )
    assert str(error) == "[-8] Account is inactive."
    with pytest.raises(FrozenInstanceError):
        error.code = 0
    assert type(result.error) is int
    assert asdict(result) == {"error": -8, "networks": [], "raw": None}


@pytest.mark.parametrize(
    "code, name, message",
    [
        (0, None, None),
        (-1, "CGI_FAIL", "Generic CGI command failure."),
        (-4, "CGI_ERROR_PASSWORD", "Device password is incorrect."),
        (-7, "CGI_ERROR_IP_BLOCKING", "Client IP is blocked by the device."),
        (-8, "CGI_ERROR_ACCOUNT_INACTIVE", "Account is inactive."),
        (1, "CGI_NOT_SUPPORT", "CGI command is not supported by this device."),
        (1012, "UNKNOWN_DEVICE_ERROR", "Unknown device error."),
    ],
)
def test_xml_and_json_use_only_device_codes(monkeypatch, code, name, message):
    xml = f"<envelope><body><error>{code}</error></body></envelope>"
    data = {"body": {"error": str(code), "message": "private-marker"}}
    monkeypatch.setattr(
        transport, "_post_cgi_xml", lambda *a, **kw: xml.encode()
    )
    monkeypatch.setattr(
        transport, "_post_cgi_json", lambda *a, **kw: json.dumps(data).encode()
    )
    camera = Camera(device_host="192.0.2.10", auth_code="test")
    expected = DeviceErrorInfo(code, name, message) if code else None
    for result in (camera.get_product_info(), camera.get_audio_volume_info()):
        for status in (result, result.raw):
            assert status.error == code
            assert status.success is (code == 0)
            assert status.error_info == expected
        assert "error_info" not in repr(result)
        assert "success" not in asdict(result)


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
