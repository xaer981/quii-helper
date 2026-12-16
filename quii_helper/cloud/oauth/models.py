from dataclasses import dataclass, field


@dataclass(frozen=True)
class CloudOAuthToken:
    """OAuth token returned by the vendor `/qvoauthv2/token` endpoint."""

    access_token: str = field(repr=False)
    refresh_token: str = field(repr=False)
    raw: dict[str, object] = field(repr=False)
