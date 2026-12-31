"""Compare a real, local Helm render with the historical Corbusier fixture.

Run explicitly via make test-corbusier-render. Ordinary collection needs no
consumer repository, cluster, Helm executable or standard input.
"""

import sys
import tomllib
import typing as typ
from collections import Counter
from pathlib import Path

import pytest
import yaml

RECORD = Path(__file__).parent / "fixtures" / "baseline" / "corbusier" / "hosting.toml"


def load_record() -> dict[str, typ.Any]:
    """Read a fresh copy of the historical Corbusier hosting record.

    Returns
    -------
    dict[str, typ.Any]
        Parsed record, which a caller may change without affecting others.

    Examples
    --------
    >>> load_record()["application"]["namespace"]
    'corbusier'
    """
    return tomllib.loads(RECORD.read_text(encoding="utf-8"))


def test_rendered_hosting_contract() -> None:
    """Check resource multiplicity and Secret selection without logging YAML."""
    app = load_record()["application"]
    try:
        resources = list(yaml.safe_load_all(sys.stdin))
    except yaml.YAMLError:
        pytest.fail("Helm produced invalid YAML")
    deployments = [item for item in resources if item["kind"] == "Deployment"]
    if len(deployments) != 1:
        pytest.fail("Expected one Corbusier Deployment")
    identities = Counter(
        f"{item['kind']}/{item['metadata']['name']}" for item in resources
    )
    if identities != Counter(app["rendered"]):
        pytest.fail("Corbusier rendered resource inventory changed")
    containers = deployments[0]["spec"]["template"]["spec"]["containers"]
    applications = [item for item in containers if item["name"] == "app"]
    if len(applications) != 1:
        pytest.fail("Expected one app container")
    _check_bindings(applications[0]["env"], app["bindings"])


def _check_bindings(
    variables: list[dict[str, object]], bindings: dict[str, dict[str, object]]
) -> None:
    """Require each application variable to select its own key on the probe."""
    for name in ("DATABASE_URL", "VALKEY_URL"):
        matches = [item for item in variables if item["name"] == name]
        if len(matches) != 1:
            pytest.fail(f"Expected one binding for {name}")
        match matches[0].get("valueFrom"):
            case {"secretKeyRef": reference}:
                pass
            case _:
                reference = None
        if reference != {**bindings[name], "name": "probe-name"}:
            pytest.fail(f"Wrong rendered Secret binding for {name}")
