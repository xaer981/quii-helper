"""JSON request and response envelopes for the local device CGI endpoint."""

from __future__ import annotations

import json
import re
from typing import Any

from quii_helper.support.errors import QuiiConnectionError


def json_cgi_status(raw: object) -> int:
    """Require an explicit integer status without coercing booleans or floats."""
    body = raw.get("body") if isinstance(raw, dict) else None
    status = body.get("error") if isinstance(body, dict) else None
    if isinstance(status, int) and not isinstance(status, bool):
        return status
    if isinstance(status, str) and re.fullmatch(
        r"[+-]?[0-9]+", status.strip()
    ):
        try:
            return int(status)
        except ValueError:
            pass
    raise QuiiConnectionError(
        "Invalid JSON CGI response: expected an integer error code"
    )


def _check_envelope_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    # json.loads normally keeps only the last occurrence of an error code.
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in ("body", "error") and key in result:
            raise ValueError("ambiguous JSON CGI envelope")
        result[key] = value
    return result


def decode_json_cgi(data: bytes) -> dict[str, Any]:
    """Reject ambiguous envelopes before the JSON decoder loses duplicate keys."""
    try:
        raw = json.loads(
            data.decode("utf-8"), object_pairs_hook=_check_envelope_keys
        )
    except (ValueError, RecursionError):
        raise QuiiConnectionError("Invalid JSON CGI response") from None
    return {"error": json_cgi_status(raw), "raw": raw}


def build_common_json_request(
    command: str,
    *,
    security: str,
    username: str,
    password: str,
    passwordencode: int = 1,
    content: dict[str, Any] | None = None,
) -> bytes:
    """Build the native common JSON CGI request envelope."""

    body: dict[str, Any] = {"command": command}
    if content is not None:
        body["content"] = content

    payload: dict[str, Any] = {
        "body": body,
        "header": {
            "security": security,
            "username": username,
            "password": password,
            "passwordencode": passwordencode,
        },
    }
    return json.dumps(payload, separators=(",", ":")).encode("utf-8")
