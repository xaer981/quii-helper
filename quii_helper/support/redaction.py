"""Helpers for removing secrets from debug output."""

from __future__ import annotations

import json
import xml.etree.ElementTree as ET
from collections.abc import Mapping
from typing import Any

REDACTED = "[REDACTED]"

_SENSITIVE_KEYS = {
    "account",
    "cloudaccount",
    "username",
    "usr",
    "usrkey",
    "pwd",
    "uri",
    "clientid",
    "dataencodekey",
    "key",
    "tdc",
    "qrcode",
    "url",
    "rtspurl",
    "location",
    "param",
    "streamkey",
    "recordresurl",
    "recordsubresurl",
    "transparentbasedata",
}
_SENSITIVE_KEY_FRAGMENTS = (
    "auth",
    "cookie",
    "password",
    "secret",
    "session",
    "token",
)


def redact_mapping(values: Mapping[str, Any]) -> dict[str, Any]:
    """Return a copy with sensitive keys replaced by a marker."""

    return {
        key: REDACTED if _is_sensitive_key(key) else value
        for key, value in values.items()
    }


def redact_xml_text(value: str) -> str:
    """Redact XML fields and attributes; never echo an unparseable body."""
    try:
        # Diagnostics can also contain sibling header/content fragments.
        document = value.lstrip().startswith("<?xml")
        root = ET.fromstring(value if document else f"<debug>{value}</debug>")
        if not document and (
            not len(root)
            or (root.text or "").strip()
            or any((child.tail or "").strip() for child in root)
        ):
            return REDACTED
        for node in root.iter():
            if _is_sensitive_key(node.tag):
                node.clear()
                node.text = REDACTED
                continue
            for name in node.attrib:
                if _is_sensitive_key(name):
                    node.set(name, REDACTED)
        if document:
            return ET.tostring(root, encoding="unicode")
        return "".join(
            ET.tostring(child, encoding="unicode") for child in root
        )
    except (ET.ParseError, ValueError, RecursionError):
        return REDACTED


def redact_json_text(value: str) -> str:
    """Redact sensitive JSON object values in a debug string."""

    try:
        parsed = json.loads(value)
        if not isinstance(parsed, (dict, list)):
            return REDACTED
        return json.dumps(_redact_json_value(parsed), ensure_ascii=False)
    except (ValueError, RecursionError):
        return REDACTED


def _redact_json_value(value: object) -> object:
    if isinstance(value, Mapping):
        return {
            key: (
                REDACTED
                if _is_sensitive_key(str(key))
                else _redact_json_value(item)
            )
            for key, item in value.items()
        }
    if isinstance(value, list):
        return [_redact_json_value(item) for item in value]
    return value


def _is_sensitive_key(key: str) -> bool:
    normalized = (
        key.rsplit("}", 1)[-1]
        .strip()
        .lower()
        .replace("_", "")
        .replace("-", "")
    )
    return normalized in _SENSITIVE_KEYS or any(
        fragment in normalized for fragment in _SENSITIVE_KEY_FRAGMENTS
    )
