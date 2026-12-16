import xml.etree.ElementTree as ET

import pytest

from quii_helper.cloud.authentication.responses import (
    parse_device_token_response,
    parse_login_response,
)
from quii_helper.cloud.http.xml import build_userauth_xml
from quii_helper.support.errors import QuiiConnectionError


def _xml(text: str) -> ET.Element:
    return ET.fromstring(text)


def test_userauth_xml_version_is_explicit_and_not_frozen_from_env(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("CLOUD_AUTH_VERSION", "unrelated-value")
    for version in ("first-version", "second-version"):
        body = build_userauth_xml(
            "test",
            lambda content: None,
            client_id="client",
            oem="OEM",
            app_id=1,
            client_type=2,
            auth_version=version,
        )
        assert ET.fromstring(body).findtext("header/version") == version


@pytest.mark.parametrize(
    "parse", [parse_login_response, parse_device_token_response]
)
@pytest.mark.parametrize(
    "status",
    [
        "",
        "<result/>",
        "<result>private-marker</result>",
        "<result>0</result><result>1</result>",
        "<result>0<child/></result>",
        "<result>0</result></header><header><result>0</result>",
    ],
)
def test_auth_requires_one_explicit_success(parse, status):
    root = _xml(
        f"<response><header>{status}<session>ok</session></header><content/></response>"
    )
    with pytest.raises(QuiiConnectionError) as caught:
        parse(root, "")
    assert "private-marker" not in str(caught.value)


@pytest.mark.parametrize(
    "session",
    [
        "",
        "<session> </session>",
        "<session><id/></session>",
        "<session>a</session><session>b</session>",
        "<session><id>a</id><id>b</id></session>",
        "<session>a<id>b</id></session>",
    ],
)
def test_login_requires_unambiguous_session(session):
    root = _xml(
        f"<response><header><result>0</result>{session}</header></response>"
    )
    with pytest.raises(QuiiConnectionError, match="session"):
        parse_login_response(root, "")


@pytest.mark.parametrize(
    "content",
    [
        "<content><deviceid>a</deviceid><device-id>b</device-id></content>",
        "<content><deviceid>a</deviceid></content><content><deviceid>b</deviceid></content>",
        "<content><deviceid/></content>",
    ],
)
def test_token_rejects_ambiguous_device_identity(content):
    with pytest.raises(QuiiConnectionError):
        parse_device_token_response(
            _xml(
                f"<response><header><result>0</result></header>{content}</response>"
            ),
            "",
        )


class CloudAuthResponseTests:
    def test_parse_login_response_reads_header_session_and_content(
        self,
    ) -> None:
        parsed = parse_login_response(
            _xml("""
                <response>
                  <header>
                    <result>0</result>
                    <session><id> session-1 </id></session>
                  </header>
                  <content>
                    <account-id> account-1 </account-id>
                    <token> token-1 </token>
                    <expire> 3600 </expire>
                  </content>
                </response>
                """),
            "<raw/>",
        )

        assert "session-1" == parsed["session_id"]
        assert "account-1" == parsed["account_id"]
        assert "token-1" == parsed["token"]
        assert "3600" == parsed["expire"]
        assert "<raw/>" == parsed["raw"]

    def test_parse_login_response_supports_legacy_session_text(self) -> None:
        parsed = parse_login_response(
            _xml("""
                <response>
                  <header><result>0</result><session>legacy</session></header>
                  <content />
                </response>
                """),
            "",
        )

        assert "legacy" == parsed["session_id"]

    def test_parse_login_response_rejects_error_result(self) -> None:
        with pytest.raises(
            QuiiConnectionError, match="cloud login result: 101"
        ):
            parse_login_response(
                _xml("""
                    <response>
                      <header><result>101</result></header>
                    </response>
                    """),
                "",
            )

    def test_parse_device_token_response_reads_camel_case_fields(self) -> None:
        parsed = parse_device_token_response(
            _xml("""
                <response>
                  <header><result>0</result></header>
                  <content>
                    <deviceid> device-1 </deviceid>
                    <dataEncodeKey> key-1 </dataEncodeKey>
                    <dynamicPassword> password-1 </dynamicPassword>
                    <pwdExpired> false </pwdExpired>
                    <transparentBasedata> basedata-1 </transparentBasedata>
                    <authCode> auth-1 </authCode>
                    <defaultOutAuthCode> default-1 </defaultOutAuthCode>
                  </content>
                </response>
                """),
            "raw-device",
        )

        assert "device-1" == parsed["device_id"]
        assert "key-1" == parsed["data_encode_key"]
        assert "password-1" == parsed["dynamic_password"]
        assert "false" == parsed["pwd_expired"]
        assert "basedata-1" == parsed["transparent_basedata"]
        assert "auth-1" == parsed["auth_code"]
        assert "default-1" == parsed["default_out_auth_code"]
        assert "raw-device" == parsed["raw"]

    def test_parse_device_token_response_supports_kebab_case_fields(
        self,
    ) -> None:
        parsed = parse_device_token_response(
            _xml("""
                <response>
                  <header><result>0</result></header>
                  <content>
                    <device-id> device-2 </device-id>
                    <data-encode-key> key-2 </data-encode-key>
                    <dynamic-password> password-2 </dynamic-password>
                    <password-expired> true </password-expired>
                    <transparent-basedata> basedata-2 </transparent-basedata>
                    <channel-num> 4 </channel-num>
                    <type> doorphone </type>
                    <model> Marilyn </model>
                    <is-hs-device> 1 </is-hs-device>
                    <from-share> 0 </from-share>
                    <share-mode> owner </share-mode>
                    <out-auth-code> auth-2 </out-auth-code>
                    <default-out-auth-code>
                      default-2
                    </default-out-auth-code>
                  </content>
                </response>
                """),
            "",
        )

        assert "device-2" == parsed["device_id"]
        assert "key-2" == parsed["data_encode_key"]
        assert "password-2" == parsed["dynamic_password"]
        assert "true" == parsed["pwd_expired"]
        assert "basedata-2" == parsed["transparent_basedata"]
        assert "4" == parsed["channel_num"]
        assert "doorphone" == parsed["device_type"]
        assert "Marilyn" == parsed["model"]
        assert "1" == parsed["is_hs_device"]
        assert "0" == parsed["from_share"]
        assert "owner" == parsed["share_mode"]
        assert "auth-2" == parsed["auth_code"]
        assert "default-2" == parsed["default_out_auth_code"]

    def test_parse_device_token_response_rejects_missing_content(self) -> None:
        with pytest.raises(
            QuiiConnectionError,
            match="device-token response content not found",
        ):
            parse_device_token_response(
                _xml("""
                    <response>
                      <header><result>0</result></header>
                    </response>
                    """),
                "",
            )
