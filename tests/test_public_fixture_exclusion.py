"""Keep the temporary Episodic extraction out of public application contracts."""

import pytest
from cyclopts.exceptions import UnknownOptionError

from khufu.cli.descriptors import COMMANDS
from khufu.cli.registry import build_app, parse_request
from khufu.schemas.contract import decode
from khufu.schemas.contract_fields import ContractError
from tests.test_application_contract import EXAMPLE


@pytest.mark.parametrize("key", ["fixture", "provider", "raw_postgres"])
def test_no_fixture_in_contract(key: str) -> None:
    """Reject fixture selectors without disabling the supported Postgres table."""
    assert decode(EXAMPLE).postgres is not None, "No positive database control"
    marker = b"[services.postgres]"
    source = EXAMPLE.replace(marker, marker + f'\n{key} = "episodic-local"'.encode())
    with pytest.raises(ContractError) as caught:
        decode(source)
    failure = caught.value.failure
    assert failure.exit == 2, "Wrong contract classification"
    assert failure.field == "/services/postgres", "Wrong rejection site"
    assert set(failure.allowed) == {"database", "instances", "owner", "storage"}, (
        "Public Postgres choices changed"
    )


def test_no_fixture_in_registry() -> None:
    """Require a valid plan request and reject its injected selector before dispatch."""
    parser = build_app()
    argv = ["plan", "create", "--app", "episodic", "--suite", "smoke"]
    assert parse_request(parser, argv).values["app"] == "episodic", "Invalid plan"
    with pytest.raises(UnknownOptionError):
        parse_request(parser, [*argv, "--postgres-fixture", "episodic-local"])
    for command in COMMANDS:
        words = [*command.path, *(item.flag for item in command.parameters)]
        assert all("fixture" not in word for word in words if word), "Fixture exposed"
