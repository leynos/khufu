"""Test local CNPG rendering from the unmodified estate candidate."""

import hashlib
import json

import hypothesis as hyp
import pytest
from hypothesis import strategies as st
from pytest_bdd import given, scenario, then, when

from khufu.platform.cnpg import Database, render_cnpg
from khufu.platform.fixtures import Target
from tests.platform_candidate import BUNDLE, DIGEST, candidate


@scenario("features/cnpg.feature", "Application isolation")
def test_isolation() -> None:
    """Exercise two real consumer names on the same platform input."""


@given("the pinned candidate bundle")
def verified() -> None:
    """Bind the test to the independently measured digest."""
    assert hashlib.sha256(BUNDLE).hexdigest() == DIGEST, "Nile Valley fixture changed"


@when("Episodic and Ghillie request databases", target_fixture="databases")
def render_pair() -> dict[str, Database]:
    """Render two applications without interpolation from production.

    Returns
    -------
    dict[str, Database]
        Resources indexed by application.
    """
    return {
        app: render_cnpg(candidate(), BUNDLE, Target(app, "local"))
        for app in ("episodic", "ghillie")
    }


@then("they have separate owners and managed endpoints")
def check_pair(databases: dict[str, Database]) -> None:
    """Check bootstrap and binding against the independent naming contract."""
    assert set(databases) == {"episodic", "ghillie"}, "missing application"
    for app, result in databases.items():
        resource = json.loads(result.resource)
        assert resource["metadata"] == {"name": f"{app}-pg", "namespace": "local"}, (
            "wrong target"
        )
        spec = resource["spec"]
        assert spec["bootstrap"]["initdb"] == {
            "database": "db_" + app,
            "owner": "user_" + app,
        }, "shared owner"
        assert spec["instances"] == 1, "production replica count inherited"
        assert spec["enableSuperuserAccess"] is False, "privileged access requested"
        assert spec["storage"] == {"size": "1Gi"}, "provider-specific storage inherited"
        assert result.secret == f"{app}-pg-app", "not the application Secret"
        assert result.service == f"{app}-pg-rw.local.svc", "wrong managed service"
        assert result.exclusions == ("HA", "failover", "backups", "restore"), (
            "coverage overclaim"
        )


@hyp.given(st.from_regex(r"[a-z][a-z0-9]{0,40}", fullmatch=True))
def test_distinct_labels(name: str) -> None:
    """Differing punctuation cannot collide with valid input labels."""
    first = render_cnpg(candidate(), BUNDLE, Target(name + "-a", "local"))
    second = render_cnpg(candidate(), BUNDLE, Target(name + "a", "local"))
    assert first.service != second.service, "endpoint collision"
    assert first.secret != second.secret, "credential collision"


@pytest.mark.parametrize("name", ["", "-app", "a_", "a.", "a" * 64, "app\n", "UPPER"])
def test_invalid_target(name: str) -> None:
    """Reject invalid applications and namespaces independently."""
    for args in ((name, "local"), ("valid", name)):
        with pytest.raises(ValueError, match="INVALID_FIXTURE_TARGET"):
            Target(*args)


@pytest.mark.parametrize(
    ("old", "new"),
    [
        (b"postgresql.cnpg.io/v1", b"wrong/v1"),
        (b"Cluster", b"Other"),
        (b"0.26.1", b"0.26.2"),
        (b"urn:nile-valley", b"urn:other"),
    ],
)
def test_substitution(old: bytes, new: bytes) -> None:
    """Verify both digest mismatch and a relocked incompatible template."""
    changed = BUNDLE.replace(old, new)
    for lock in (candidate(), candidate(changed)):
        with pytest.raises(ValueError, match="INVALID_FIXTURE"):
            render_cnpg(lock, changed, Target("app", "local"))


def test_locked_resources() -> None:
    """Preserve the estate budget while using the locally locked image."""
    result = render_cnpg(candidate(), BUNDLE, Target("app", "local"))
    spec = json.loads(result.resource)["spec"]
    original = json.loads(BUNDLE)["cnpg"]["resource"]["spec"]
    assert spec["resources"] == original["resources"], "changed resource budget"
    image = json.loads(candidate().encoding)["images"]["postgresql"]
    assert spec["imageName"] == f"{image['image']}@sha256:{image['sha256']}", (
        "image drift"
    )


@pytest.mark.parametrize("source", [b"{", b"[]", b"{}", b"null"])
def test_malformed_bundle(source: bytes) -> None:
    """Map syntax, missing-key and invalid-type failures to a stable refusal."""
    with pytest.raises(ValueError, match=r"^INVALID_FIXTURE$"):
        render_cnpg(candidate(source), source, Target("app", "local"))


@pytest.mark.parametrize("budget", [None, {}, "provider-default"])
def test_invalid_resource_budget(budget: object) -> None:
    """An incomplete estate budget must not reach a local manifest."""
    bundle = json.loads(BUNDLE)
    bundle["cnpg"]["resource"]["spec"]["resources"] = budget
    source = json.dumps(bundle).encode()
    with pytest.raises(ValueError, match=r"^INVALID_FIXTURE$"):
        render_cnpg(candidate(source), source, Target("app", "local"))
