"""Protect Corbusier operator hosting and application Secret bindings.

Read the historical hosting fixture to verify namespace separation, the
Valkey API discrepancy and both credential paths. These tests complement
the real Helm render without installing controllers or reading Secrets.
"""

import tomllib
import urllib.parse
from pathlib import Path

import pytest
import tomli_w
from hypothesis import example, given
from hypothesis import strategies as st

RECORD = Path(__file__).parent / "fixtures" / "baseline" / "corbusier" / "hosting.toml"


def test_distinct_operator_and_application_namespaces() -> None:
    """Keep operator releases separate from their application instances."""
    record = tomllib.loads(RECORD.read_text(encoding="utf-8"))
    operators = record["operators"]
    namespaces = {operator["namespace"] for operator in operators.values()}
    assert namespaces == {"cnpg-system", "valkey-operator-system"}, (
        "Operator namespace drift"
    )
    assert record["application"]["namespace"] == "corbusier", (
        "Application namespace drift"
    )
    assert record["application"]["namespace"] not in namespaces, (
        "Shared controller namespace"
    )
    assert record["database"]["spec"]["bootstrap"]["initdb"] == {
        "database": "corbusier",
        "owner": "corbusier",
    }, "Wrong database bootstrap"
    assert record["database"]["apiVersion"] == "postgresql.cnpg.io/v1", "Wrong CNPG API"
    assert record["database"]["kind"] == "Cluster", "Wrong CNPG kind"


def test_valkey_hazard_remains_visible() -> None:
    """Distinguish emitted resources from the upstream example and its shards."""
    record = tomllib.loads(RECORD.read_text(encoding="utf-8"))
    emitted = record["cache"]
    upstream = record["upstream"]
    assert emitted["kind"] == upstream["kind"] == "Valkey", "Wrong Valkey kind"
    assert emitted["apiVersion"] == "valkey.io/v1alpha1", "Source API mismatch"
    assert upstream["apiVersion"] == "hyperspike.io/v1", "Upstream API mismatch"
    assert emitted["spec"]["replicas"] == 1, "Source replica count changed"
    assert "nodes" not in emitted["spec"], "Source omitted shard count"
    assert upstream["nodes"] == 3, "Upstream shard count changed"


@pytest.mark.parametrize(
    ("variable", "service", "suffix", "field"),
    [
        ("DATABASE_URL", "database", "-app", "uri"),
        ("VALKEY_URL", "cache", "", "password"),
    ],
)
def test_trace_secret_binding(
    variable: str, service: str, suffix: str, field: str
) -> None:
    """Trace a rendered variable through the application to its operator Secret."""
    original = RECORD.read_text(encoding="utf-8")
    expected = (service, suffix, field)
    _trace_binding(original, variable, expected)
    redirected = tomllib.loads(original)
    bindings = redirected["application"]["bindings"]
    other = "VALKEY_URL" if variable == "DATABASE_URL" else "DATABASE_URL"
    bindings[variable]["key"] = bindings[other]["key"]
    with pytest.raises(AssertionError, match="Wrong key mapping"):
        _trace_binding(tomli_w.dumps(redirected), variable, expected)


def _trace_binding(
    document: str, variable: str, expected: tuple[str, str, str]
) -> None:
    """Follow one binding from the supplied TOML to its operator field."""
    service, suffix, field = expected
    record = tomllib.loads(document)
    app = record["application"]
    instance = record[service]
    binding = app["bindings"][variable]
    assert binding["optional"] is True, "Optional flag changed"
    assert binding["key"] == variable, "Wrong key mapping"
    assert app["existingSecretName"] == app["secret"]["name"], (
        "Chart selects wrong Secret"
    )
    source = app["secret"]["sources"][binding["key"]]
    assert source["namespace"] == instance["namespace"] == app["namespace"], (
        "Namespace drift"
    )
    assert source["name"] == instance["name"] + suffix, "Wrong source Secret"
    assert source["field"] == field, "Wrong source key"


@given(component=st.text())
@example(component="probe@/:?#%雪")
def test_valkey_uri_uses_password_only_authentication(component: str) -> None:
    """Preserve the empty username and encoded password position."""
    record = tomllib.loads(RECORD.read_text(encoding="utf-8"))
    source = record["application"]["secret"]["sources"]["VALKEY_URL"]
    cache = record["cache"]
    host = f"{cache['name']}.{cache['namespace']}.svc.cluster.local"
    encoded = urllib.parse.quote(component, safe="")
    rendered = source["uri_template"].format(
        scheme=source["scheme"],
        encoded_password=encoded,
        host=source["host"],
        port=source["port"],
    )
    assert rendered == f"redis://:{encoded}@{host}:6379", (
        "Valkey requires an empty username and a percent-encoded password"
    )
    parsed = urllib.parse.urlsplit(rendered)
    assert parsed.username is not None, "Missing username delimiter"
    assert not parsed.username, "Valkey username must be empty"
    assert parsed.password is not None, "Missing password delimiter"
    assert urllib.parse.unquote(parsed.password) == component, "URI did not round trip"
    assert parsed.hostname == host, "Incorrect cache host"
    assert parsed.port == 6379, "Incorrect cache port"
