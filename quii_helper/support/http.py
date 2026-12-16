"""Transport policy shared by credential-bearing HTTP requests."""

import urllib.request
from typing import Any
from urllib.parse import urlsplit

from quii_helper.support.errors import ConfigurationError


class NoRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Keep credentials and client certificates on the original endpoint."""

    def redirect_request(
        self,
        req: Any,
        fp: Any,
        code: int,
        msg: str,
        headers: Any,
        newurl: str,
    ) -> None:
        return None


def require_cloud_https(url: str, name: str | None = None) -> None:
    """Validate the base URL before adding any protocol-specific query."""
    try:
        parts = urlsplit(url)
        if (
            parts.scheme == "https"
            and parts.hostname
            and parts.port != 0
            and parts.username is None
            and not any(c in url for c in ("?", "#", "\\"))
            and url.isprintable()
            and not any(c.isspace() for c in url)
        ):
            return
    except ValueError:
        pass
    hint = "Use an HTTPS URL without user info, query or fragment."
    if name:
        raise ConfigurationError.for_setting(
            name, hint, message=f"{name}: {hint}"
        )
    raise ConfigurationError(f"Invalid cloud endpoint. {hint}")
