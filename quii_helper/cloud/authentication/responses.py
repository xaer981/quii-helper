import re
import xml.etree.ElementTree as ET

from quii_helper.support.errors import QuiiConnectionError


def _success_header(root: ET.Element, operation: str) -> ET.Element:
    headers = root.findall("header")
    if len(headers) != 1:
        raise QuiiConnectionError(f"{operation} requires one response header")
    header = headers[0]
    results = header.findall("result")
    if len(results) != 1 or len(results[0]):
        raise QuiiConnectionError(f"{operation} requires one result")
    result = (results[0].text or "").strip()
    if not re.fullmatch(r"-?[0-9]{1,10}", result):
        raise QuiiConnectionError(f"{operation} returned an invalid result")
    if result != "0":
        raise QuiiConnectionError(f"{operation} result: {result}")
    return header


def parse_login_response(root: ET.Element, raw: str) -> dict[str, str]:
    header = _success_header(root, "cloud login")
    sessions = header.findall("session")
    if len(sessions) != 1:
        raise QuiiConnectionError("cloud login requires one session")
    session = sessions[0]
    if len(session):
        ids = session.findall("id")
        if (
            len(ids) != 1
            or len(ids[0])
            or (session.text or "").strip()
            or any((child.tail or "").strip() for child in session)
        ):
            raise QuiiConnectionError(
                "cloud login returned an invalid session"
            )
        session = ids[0]
    session_id = (session.text or "").strip()
    if not session_id:
        raise QuiiConnectionError("cloud login returned no session id")
    return {
        "session_id": session_id,
        "account_id": (root.findtext("./content/account-id") or "").strip(),
        "token": (root.findtext("./content/token") or "").strip(),
        "expire": (root.findtext("./content/expire") or "").strip(),
        "raw": raw,
    }


def parse_device_token_response(
    root: ET.Element, raw: str, *, expected_device_id: str | None = None
) -> dict[str, str]:
    _success_header(root, "device-token")
    contents = root.findall("content")
    if not contents:
        raise QuiiConnectionError("device-token response content not found")
    if len(contents) != 1:
        raise QuiiConnectionError("ambiguous device-token response content")
    content = contents[0]
    identities = [
        node
        for node in content
        if node.tag in ("deviceid", "device-id", "deviceId")
    ]
    device_id = ""
    # Some servers omit the echo entirely. An explicit identity must match.
    if identities:
        device_id = (identities[0].text or "").strip()
        if len(identities) != 1 or len(identities[0]) or not device_id:
            raise QuiiConnectionError("invalid device-token device id")
        if expected_device_id is not None and device_id != expected_device_id:
            raise QuiiConnectionError(
                "cloud token identifies a different device"
            )

    return {
        "device_id": device_id,
        "channel_num": (
            content.findtext("channelNum")
            or content.findtext("channel-num")
            or ""
        ).strip(),
        "device_type": (
            content.findtext("type") or content.findtext("device-type") or ""
        ).strip(),
        "model": (content.findtext("model") or "").strip(),
        "is_hs_device": (
            content.findtext("isHsDevice")
            or content.findtext("is-hs-device")
            or ""
        ).strip(),
        "from_share": (
            content.findtext("fromShare")
            or content.findtext("from-share")
            or ""
        ).strip(),
        "share_mode": (
            content.findtext("shareMode")
            or content.findtext("share-mode")
            or ""
        ).strip(),
        "data_encode_key": (
            content.findtext("dataEncodeKey")
            or content.findtext("data-encode-key")
            or ""
        ).strip(),
        "dynamic_password": (
            content.findtext("dynamicPassword")
            or content.findtext("dynamic-password")
            or ""
        ).strip(),
        "pwd_expired": (
            content.findtext("pwdExpired")
            or content.findtext("password-expired")
            or ""
        ).strip(),
        "transparent_basedata": (
            content.findtext("transparentBasedata")
            or content.findtext("transparent-basedata")
            or ""
        ).strip(),
        "auth_code": (
            content.findtext("authCode")
            or content.findtext("out-auth-code")
            or content.findtext("auth-code")
            or ""
        ).strip(),
        "default_out_auth_code": (
            content.findtext("defaultOutAuthCode")
            or content.findtext("default-out-auth-code")
            or ""
        ).strip(),
        "raw": raw,
    }
