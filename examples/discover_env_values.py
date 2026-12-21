"""Discover cloud region and service endpoints for `.env`.

Fill the APK-derived values in `.env` first:

- CLOUD_SERVICE_URL
- CAMERA_OEM
- CLOUD_CLIENT_UUID

The script uses the same mTLS service-discovery request as the native P2P SDK.
It does not need the cloud account password.
"""

from __future__ import annotations

from urllib.parse import urljoin

from quii_helper.cloud.services.discovery import query_service_addresses
from quii_helper.config import load_config
from quii_helper.support.errors import ConfigurationError, QuiiConnectionError
from quii_helper.support.http import require_cloud_https
from quii_helper.support.log import configure_logging

USERAUTH_PATH = "/auth/user"
SERVER_TYPES = ("userapp", "p2papp", "natcheck", "appinfo")


def main() -> None:
    """Print discovered values that can be copied into `.env`."""
    configure_logging(replace_existing=True)
    config = load_config(ip_region_id=0)
    response = query_service_addresses(config, server_types=SERVER_TYPES)
    if response.result != 0 or response.client_region_id <= 0:
        raise QuiiConnectionError("Discovery did not return a usable region")

    print(f"IP_REGION_ID={response.client_region_id}")

    userapp = response.find("userapp")
    if userapp and userapp.query_result in (0, 1):
        try:
            require_cloud_https(userapp.url)
        except ConfigurationError:
            pass
        else:
            print(f"CLOUD_AUTH_URL={urljoin(userapp.url, USERAUTH_PATH)}")
            return
    print("# No usable HTTPS userapp address. Check the original app.")


if __name__ == "__main__":
    main()
