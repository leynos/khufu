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
    """Compare the render on standard input with the historical record."""
    check_rendered_contract(parse_render(sys.stdin), load_record()["application"])


def parse_render(stream: str | typ.TextIO) -> list[dict[str, typ.Any]]:
    """Parse a Helm render, refusing documents that name no resource.

    Returns
    -------
    list[dict[str, typ.Any]]
        One mapping per document, each with a kind and a metadata name.

    Examples
    --------
    >>> parse_render("{kind: Service, metadata: {name: corbusier}}")
    [{'kind': 'Service', 'metadata': {'name': 'corbusier'}}]
    """
    try:
        documents = list(yaml.safe_load_all(stream))
    except yaml.YAMLError:
        pytest.fail("Helm produced invalid YAML")
    for position, document in enumerate(documents, start=1):
        match document:
            case {"kind": str(), "metadata": {"name": str()}}:
                pass
            case _:
                pytest.fail(f"Rendered document {position} names no resource")
    return documents


def check_rendered_contract(
    resources: list[dict[str, typ.Any]], app: dict[str, typ.Any]
) -> None:
    """Check resource multiplicity and Secret selection without logging YAML.

    Examples
    --------
    Pass parsed resources and the application section of the record. Any
    difference fails the calling test with a named diagnostic.

    >>> check_rendered_contract(resources, load_record()["application"])
    """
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
