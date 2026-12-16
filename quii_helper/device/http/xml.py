import re
import xml.etree.ElementTree as ET
from typing import cast

from quii_helper.support.errors import QuiiConnectionError


def parse_response_xml(
    command: str, data: str | bytes
) -> tuple[ET.Element, int]:
    """Require one unambiguous device status, never infer success."""
    try:
        root = ET.fromstring(data)
        # Some read-only replies (e.g. get.shape.mirror) use "envelop".
        if root.tag != "envelope" and not (
            root.tag == "envelop" and command.startswith("get.")
        ):
            raise ValueError
        (body,) = root.findall("body")
        (error,) = body.findall("error")
        text = (error.text or "").strip()
        if len(error) or not re.fullmatch(r"[+-]?[0-9]+", text):
            raise ValueError
        return body, int(text)
    except (ET.ParseError, LookupError, ValueError):
        raise QuiiConnectionError(
            "Invalid CGI response: expected one body and one integer error code"
        ) from None


def build_request_xml(
    command: str,
    security: str,
    username: str,
    password: str,
    nc: str | None = None,
    passwordencode: str | None = None,
    content: ET.Element | None = None,
) -> bytes:
    envelope = ET.Element("envelope")

    body = ET.SubElement(envelope, "body")
    ET.SubElement(body, "command").text = command
    content_element = ET.SubElement(body, "content")
    if content is not None:
        if content.tag == "content":
            body.remove(content_element)
            body.append(content)
        else:
            content_element.append(content)

    header = ET.SubElement(envelope, "header")
    ET.SubElement(header, "password").text = password
    if passwordencode is not None:
        ET.SubElement(header, "passwordencode").text = passwordencode
    ET.SubElement(header, "security").text = security
    ET.SubElement(header, "username").text = username
    if nc:
        ET.SubElement(header, "nc").text = nc

    return cast(
        bytes, ET.tostring(envelope, encoding="utf-8", xml_declaration=False)
    )
