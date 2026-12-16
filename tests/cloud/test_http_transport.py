import gzip
import io
import urllib.error
import urllib.request
from email.message import Message
from http.cookiejar import CookieJar
from unittest.mock import Mock

import pytest

from quii_helper import AutonomousConfig
from quii_helper.cloud.http import transport
from quii_helper.cloud.iot.client import request_iot_command_support
from quii_helper.cloud.oauth.client import request_oauth_token
from quii_helper.cloud.services import discovery
from quii_helper.cloud.shadow.client import request_device_shadow_info
from quii_helper.support.errors import ConfigurationError, QuiiConnectionError

XML = (
    b"<envelope><header><result>0</result>"
    b"<session>private-session</session></header><content>"
    b"<recordresurl>https://media.example/private-video</recordresurl>"
    b"<recordsubresurl>https://media.example/private-image</recordsubresurl>"
    b"<text>hello</text></content></envelope>"
)


class _Response:
    def __init__(self, body: bytes, headers: dict[str, str]) -> None:
        self.body = body
        self.headers = Message()
        for name, value in headers.items():
            self.headers[name] = value
        self.status = 200

    def __enter__(self) -> "_Response":
        return self

    def __exit__(self, *_args: object) -> None:
        pass

    def read(self) -> bytes:
        return self.body

    def info(self) -> Message:
        return self.headers


@pytest.fixture
def opener(monkeypatch: pytest.MonkeyPatch) -> Mock:
    mocked = Mock()
    mocked.open.return_value = _Response(
        XML, {"Content-Type": "application/xml"}
    )
    monkeypatch.setattr(
        transport, "build_cloud_opener", Mock(return_value=mocked)
    )
    return mocked


@pytest.mark.parametrize(
    "url",
    [
        "http://auth.example",
        "file:///private",
        "https://",
        "https://user:private-marker@auth.example",
        "https://auth.example:99999",
        "https://auth.example?token=private-marker",
        "https://auth.example/#fragment",
        "https://host\n.example",
        "https://[",
    ],
)
def test_userauth_rejects_invalid_endpoints_before_open(opener, url):
    with pytest.raises(ConfigurationError, match="HTTPS") as caught:
        transport.request_userauth(
            b"<request/>", auth_url=url, verify_tls=False
        )
    assert "private-marker" not in str(caught.value)
    opener.open.assert_not_called()


@pytest.mark.parametrize(
    "target", ["http://cloud.example", "https://other.example"]
)
def test_opener_never_redirects_credentials(target):
    opener = transport.build_cloud_opener()
    (handler,) = [
        h
        for h in opener.handlers
        if isinstance(h, urllib.request.HTTPRedirectHandler)
    ]
    req = urllib.request.Request(
        "https://cloud.example", headers={"token": "test"}
    )
    assert (
        handler.redirect_request(req, None, 302, "redirect", {}, target)
        is None
    )


def test_http_discovery_rejected_before_loading_certificates(monkeypatch):
    context = Mock(side_effect=AssertionError("created TLS context"))
    monkeypatch.setattr(discovery.ssl, "create_default_context", context)
    config = AutonomousConfig(service_url="http://discovery.example")
    with pytest.raises(ConfigurationError, match="CLOUD_SERVICE_URL"):
        discovery.query_service_addresses(config)
    context.assert_not_called()


def test_discovery_uses_client_context_with_redirect_protection(monkeypatch):
    context = Mock()
    monkeypatch.setattr(
        discovery.ssl, "create_default_context", Mock(return_value=context)
    )
    opener = Mock()
    opener.open.return_value = _Response(XML, {})
    factory = Mock(return_value=opener)
    monkeypatch.setattr(discovery, "build_cloud_opener", factory)
    config = AutonomousConfig(
        service_url="https://discovery.example", oem="OEM", client_id="id"
    )
    assert discovery.query_service_addresses(config).result == 0
    context.load_cert_chain.assert_called_once()
    factory.assert_called_once_with(context=context)
    assert opener.open.call_args.args[0].full_url.startswith(
        "https://discovery.example/"
    )


def test_openapi_clients_reject_insecure_discovered_services(monkeypatch):
    def offline(*args, **kwargs):
        pytest.fail("attempted network access")

    monkeypatch.setattr(urllib.request.OpenerDirector, "open", offline)
    url = "http://example.invalid"
    with pytest.raises(ConfigurationError, match="HTTPS"):
        request_oauth_token(
            url, AutonomousConfig(), timeout=1, verify_tls=False
        )
    with pytest.raises(ConfigurationError, match="HTTPS"):
        request_iot_command_support(
            url,
            token="test",
            device_id="id",
            password="test",
            timeout=1,
            verify_tls=False,
        )
    with pytest.raises(ConfigurationError, match="HTTPS"):
        request_device_shadow_info(
            url, token="test", thing_id="id", timeout=1, verify_tls=False
        )


@pytest.mark.parametrize("encoding", [None, "identity", "gzip", "GZip"])
def test_http_xml_negotiates_and_decodes_only_supported_compression(
    opener: Mock, encoding: str | None
) -> None:
    headers = {"Content-Type": "application/xml; charset=utf-8"}
    if encoding is not None:
        headers["cOnTeNt-EnCoDiNg"] = encoding
    body = (
        gzip.compress(XML) if encoding and encoding.lower() == "gzip" else XML
    )
    opener.open.return_value = _Response(body, headers)

    root, raw = transport.request_userauth(
        b"<request/>",
        auth_url="https://alarm.example/UserAlarm",
        verify_tls=False,
    )

    assert root.findtext("content/text") == "hello"
    assert raw == XML.decode("utf-8")
    assert opener.open.call_count == 1
    request = opener.open.call_args.args[0]
    assert request.get_method() == "POST"
    assert request.data == b"<request/>"
    assert (
        dict((key.lower(), value) for key, value in request.header_items())[
            "accept-encoding"
        ]
        == "gzip"
    )


@pytest.mark.parametrize("isolated", [False, True])
def test_request_uses_an_explicit_or_fresh_cookie_jar(
    opener: Mock,
    monkeypatch: pytest.MonkeyPatch,
    isolated: bool,
) -> None:
    factory = transport.build_cloud_opener
    jar = CookieJar() if isolated else None
    transport.request_userauth(
        b"<request/>",
        auth_url="https://alarm.example",
        cookie_jar=jar,
    )
    used_jar = factory.call_args.kwargs["cookie_jar"]
    assert isinstance(used_jar, CookieJar)
    assert jar is None or used_jar is jar
    factory.assert_called_once_with(verify_tls=True, cookie_jar=used_jar)
    request = opener.open.call_args.args[0]
    assert request.get_header("Cookie") is None


def test_cookie_round_trip_uses_isolated_jar_across_opener_instances(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    jar = CookieJar()
    first = transport.build_cloud_opener(verify_tls=False, cookie_jar=jar)
    processor = next(
        handler
        for handler in first.handlers
        if isinstance(handler, urllib.request.HTTPCookieProcessor)
    )
    assert processor.cookiejar is jar
    processor.http_response(
        urllib.request.Request("https://alarm.example/UserAlarm"),
        _Response(b"", {"Set-Cookie": "alarm_session=private-alarm; Path=/"}),
    )
    second = transport.build_cloud_opener(verify_tls=False, cookie_jar=jar)
    processor = next(
        handler
        for handler in second.handlers
        if isinstance(handler, urllib.request.HTTPCookieProcessor)
    )
    request = urllib.request.Request("https://alarm.example/UserAlarm")
    processor.http_request(request)
    assert request.get_header("Cookie") == "alarm_session=private-alarm"
    assert transport.dump_cookie_jar() == []
    assert transport.dump_cookie_jar(cookie_jar=jar) == [
        "alarm_session=[REDACTED]"
    ]


def test_default_openers_never_share_previous_account_cookies():
    first = transport.build_cloud_opener()
    second = transport.build_cloud_opener()
    processors = [
        next(
            handler
            for handler in opener.handlers
            if isinstance(handler, urllib.request.HTTPCookieProcessor)
        )
        for opener in (first, second)
    ]
    processors[0].http_response(
        urllib.request.Request("https://auth.example/login"),
        _Response(b"", {"Set-Cookie": "session=synthetic-account-a; Path=/"}),
    )
    assert processors[0].cookiejar is not processors[1].cookiejar
    request = urllib.request.Request("https://auth.example/login")
    processors[1].http_request(request)
    assert request.get_header("Cookie") is None


def test_default_requests_allocate_independent_cookie_jars(opener):
    factory = transport.build_cloud_opener
    for _ in range(2):
        transport.request_userauth(
            b"<request/>", auth_url="https://auth.example"
        )
    first, second = [
        call.kwargs["cookie_jar"] for call in factory.call_args_list
    ]
    assert isinstance(first, CookieJar) and isinstance(second, CookieJar)
    assert first is not second


@pytest.mark.parametrize("encoding", ["br", "deflate", "gzip, br"])
def test_unadvertised_compression_is_rejected_explicitly(
    opener: Mock, encoding: str
) -> None:
    opener.open.return_value = _Response(
        b"private-body", {"Content-Encoding": encoding}
    )
    with pytest.raises(
        QuiiConnectionError, match="Content-Encoding"
    ) as exc_info:
        transport.request_userauth(
            b"<request/>", auth_url="https://alarm.example"
        )
    assert "private-body" not in str(exc_info.value)
    assert opener.open.call_count == 1


@pytest.mark.parametrize("body", [b"private-body", gzip.compress(XML)[:12]])
def test_broken_gzip_is_not_parsed_or_exposed(
    opener: Mock, body: bytes
) -> None:
    opener.open.return_value = _Response(body, {"Content-Encoding": "gzip"})
    with pytest.raises(QuiiConnectionError, match="invalid gzip") as exc_info:
        transport.request_userauth(
            b"<request/>", auth_url="https://alarm.example"
        )
    assert "private-body" not in str(exc_info.value)


def test_non_xml_error_reports_http_metadata_without_body(
    opener: Mock, monkeypatch: pytest.MonkeyPatch
) -> None:
    logger = Mock()
    monkeypatch.setattr(transport, "logger", logger)
    opener.open.return_value = _Response(
        b"HTTP/1.1 private-response", {"Content-Type": "text/plain"}
    )
    with pytest.raises(QuiiConnectionError, match="not valid XML") as exc_info:
        transport.request_userauth(
            b"<request/>", auth_url="https://alarm.example", debug=True
        )
    message = str(exc_info.value)
    assert "status=200" in message
    assert "content_type='text/plain'" in message
    assert "content_encoding='identity'" in message
    assert "private-response" not in message
    logger.debug.assert_not_called()


def test_gzip_debug_output_redacts_decoded_session_and_resource_urls(
    opener: Mock, monkeypatch: pytest.MonkeyPatch
) -> None:
    logger = Mock()
    monkeypatch.setattr(transport, "logger", logger)
    opener.open.return_value = _Response(
        gzip.compress(XML), {"Content-Encoding": "gzip"}
    )
    transport.request_userauth(
        XML, auth_url="https://alarm.example", debug=True
    )
    output = str(logger.debug.call_args_list)
    assert "private-session" not in output
    assert "private-video" not in output
    assert "private-image" not in output
    assert "hello" in output


@pytest.mark.parametrize("body", [gzip.compress(XML), b"private-body"])
def test_compressed_http_error_preserves_status_and_redacts_debug_body(
    opener: Mock, monkeypatch: pytest.MonkeyPatch, body: bytes
) -> None:
    logger = Mock()
    monkeypatch.setattr(transport, "logger", logger)
    headers = Message()
    headers["Content-Encoding"] = "gzip"
    error = urllib.error.HTTPError(
        "https://alarm.example", 403, "Forbidden", headers, io.BytesIO(body)
    )
    opener.open.side_effect = error
    with pytest.raises(urllib.error.HTTPError) as exc_info:
        transport.request_userauth(
            XML, auth_url="https://alarm.example", debug=True
        )
    assert exc_info.value is error
    assert opener.open.call_count == 1
    output = str(logger.debug.call_args_list)
    for private in ("private-session", "private-video", "private-body"):
        assert private not in output
