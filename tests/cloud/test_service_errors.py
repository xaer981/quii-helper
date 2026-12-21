import pytest

from examples import discover_env_values
from quii_helper.cloud.services.config_apply import apply_discovered_services
from quii_helper.cloud.services.query_parser import (
    parse_service_query_response,
)
from quii_helper.config import (
    AutonomousConfig,
    ServiceEntry,
    ServiceQueryResponse,
)
from quii_helper.support.errors import QuiiConnectionError


def _response(*servers: ServiceEntry) -> ServiceQueryResponse:
    return ServiceQueryResponse(
        seq=1,
        timestamp=0,
        result=0,
        client_region_id=0,
        re_maxtime=0,
        ip_validity=0,
        servers=list(servers),
    )


@pytest.mark.parametrize(
    "payload",
    [
        "<not-xml>private-marker",
        "<response><content>private-marker</content></response>",
        "<response><header><result>private-marker</result></header><content/></response>",
        "<response><header/><content><server><regionid>private-marker</regionid></server></content></response>",
    ],
)
def test_discovery_errors_do_not_quote_server_data(payload):
    with pytest.raises(QuiiConnectionError) as caught:
        parse_service_query_response(payload)
    assert "private-marker" not in str(caught.value)


@pytest.mark.parametrize(
    "url,usable",
    [
        ("https://auth.example:8443/private-marker", True),
        ("https://auth.example?token=private-marker", False),
        ("https://user:private-marker@auth.example", False),
        ("http://auth.example", False),
        ("https://[", False),
    ],
)
def test_discovery_example_prints_only_safe_settings(
    monkeypatch, capsys, url, usable
):
    response = _response(
        ServiceEntry(
            "userapp", 1, 3, url, uri="private-marker", param="private-marker"
        ),
        ServiceEntry(
            "p2papp", 1, 3, "mqtts://private-marker", param="private-marker"
        ),
    )
    response.client_region_id = 3
    monkeypatch.setattr(
        discover_env_values, "configure_logging", lambda **kw: None
    )
    monkeypatch.setattr(
        discover_env_values, "load_config", lambda **kw: AutonomousConfig()
    )
    monkeypatch.setattr(
        discover_env_values,
        "query_service_addresses",
        lambda *a, **kw: response,
    )
    discover_env_values.main()
    out = capsys.readouterr().out
    assert "IP_REGION_ID=3" in out
    assert "private-marker" not in out
    if usable:
        assert "CLOUD_AUTH_URL=https://auth.example:8443/auth/user" in out
    else:
        assert "CLOUD_AUTH_URL=" not in out
    response.result = -1
    with pytest.raises(QuiiConnectionError):
        discover_env_values.main()
    assert not capsys.readouterr().out


class CloudServiceErrorsTests:
    def test_query_parser_reports_malformed_response_as_connection_error(
        self,
    ) -> None:
        with pytest.raises(
            QuiiConnectionError, match="unexpected query-hlrv2 response"
        ):
            parse_service_query_response("<response><header /></response>")

    def test_apply_discovered_services_reports_missing_p2papp(self) -> None:
        with pytest.raises(
            QuiiConnectionError, match="query-hlrv2 did not return p2papp"
        ):
            apply_discovered_services(AutonomousConfig(), _response())

    def test_apply_discovered_services_reports_missing_natcheck(self) -> None:
        response = _response(
            ServiceEntry(
                server_type="p2papp",
                query_result=0,
                region_id=1,
                url="https://p2p.example:443",
            )
        )

        with pytest.raises(
            QuiiConnectionError, match="query-hlrv2 did not return natcheck"
        ):
            apply_discovered_services(AutonomousConfig(), response)
