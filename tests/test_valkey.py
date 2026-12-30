"""Reject incompatible Hyperspike resources before submission."""

import json

import pytest
from pytest_bdd import given, scenario, then, when

from khufu.platform.fixtures import Target
from khufu.platform.valkey import render_valkey
from tests.platform_candidate import BUNDLE, candidate

TARGET = Target("corbusier", "local")


def test_render() -> None:
    """Check operator-specific topology, password and storage together."""
    resource = json.loads(render_valkey(candidate(), BUNDLE, TARGET, "single-primary"))
    assert resource["apiVersion"] == "hyperspike.io/v1", "wrong API"
    assert resource["kind"] == "Valkey", "wrong kind"
    assert resource["metadata"]["namespace"] == "local", "wrong namespace"
    spec = resource["spec"]
    assert (spec["nodes"], spec["replicas"]) == (1, 0), "wrong topology"
    assert spec["anonymousAuth"] is False, "anonymous access"
    password = {"name": "corbusier-valkey-auth", "key": "password"}
    storage = {"resources": {"requests": {"storage": "1Gi"}}}
    assert spec["servicePassword"] == password, "wrong credential"
    assert spec["storage"] == storage, "cloud storage drift"


@pytest.mark.parametrize(
    ("field", "value", "code"),
    [
        ("nodes", 2, "UNSUPPORTED_SERVICE_TOPOLOGY"),
        ("nodes", True, "UNSUPPORTED_SERVICE_TOPOLOGY"),
        ("replicas", 1, "UNSUPPORTED_SERVICE_TOPOLOGY"),
        ("replicas", False, "UNSUPPORTED_SERVICE_TOPOLOGY"),
        ("servicePassword", {}, "INVALID_VALKEY_AUTH"),
        ("anonymousAuth", True, "INVALID_VALKEY_AUTH"),
        ("tls", True, "INVALID_VALKEY_AUTH"),
    ],
)
def test_shape(field: str, value: object, code: str) -> None:
    """Rebind deliberately incompatible input to isolate semantic checks."""
    bundle = json.loads(BUNDLE)
    bundle["valkey"]["resource"]["spec"][field] = value
    source = json.dumps(bundle).encode()
    with pytest.raises(ValueError, match=code):
        render_valkey(candidate(source), source, TARGET, "single-primary")


@pytest.mark.parametrize(
    ("old", "new"),
    [
        (b"hyperspike.io/v1", b"valkey.io/v1"),
        (b"hyperspike.io/v1", b"hyperspike.io/v1alpha1"),
        (b'"Valkey"', b'"Cluster"'),
    ],
)
def test_identity(old: bytes, new: bytes) -> None:
    """Reject each displaced component of the group, version and kind."""
    source = BUNDLE.replace(old, new)
    with pytest.raises(ValueError, match="INVALID_FIXTURE"):
        render_valkey(candidate(source), source, TARGET, "single-primary")


@scenario("features/valkey.feature", "Declared clustered client")
def test_clustered() -> None:
    """A clustered client must never receive single-primary semantics."""


@given("the single-primary fixture")
def single() -> None:
    """Require a real source shape."""
    assert json.loads(BUNDLE)["valkey"]["resource"]["spec"]["nodes"] == 1, "bad fixture"


@when("a clustered client requests Valkey", target_fixture="failure")
def clustered() -> str:
    """Capture the refusal for an incompatible client.

    Returns
    -------
    str
        Stable capability code.
    """
    with pytest.raises(ValueError, match="UNSUPPORTED") as caught:
        render_valkey(candidate(), BUNDLE, TARGET, "clustered")
    return str(caught.value)


@then("the topology is unsupported")
def unsupported(failure: str) -> None:
    """Require the exact machine-readable capability failure."""
    assert failure == "UNSUPPORTED_SERVICE_TOPOLOGY", "unexpected rejection"
