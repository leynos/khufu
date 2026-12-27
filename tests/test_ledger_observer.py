"""Observe the ledger through application-level operations."""

from pathlib import Path

import hypothesis as hyp
from hypothesis import strategies as st
from pytest_bdd import given, scenario, then, when

from khufu.adapters.ledger import ledger
from khufu.application.ledger import append
from khufu.domain.ledger import Digest, Environment


@scenario("features/ledger.feature", "An observer reopens a committed environment")
def test_reopen() -> None:
    """Run the reopen scenario."""


@given("a committed environment", target_fixture="original")
def committed(tmp_path: Path) -> Environment:
    """Persist an environment.

    Returns
    -------
    Environment
        The committed row.
    """
    assert isinstance(tmp_path, Path), "Invalid path fixture"
    owner = Environment(Digest.of(b"preview"))
    with ledger(tmp_path) as store:
        append(store, owner)
    return owner


@when("an independent observer reopens the ledger", target_fixture="observed")
def read_back(tmp_path: Path, original: Environment) -> Environment | None:
    """Read through another connection.

    Returns
    -------
    Environment | None
        The stored row if present.
    """
    with ledger(tmp_path) as store:
        return store.lookup(Environment, original.environment)


@then("the environment identity is unchanged")
def compare(original: Environment, observed: Environment | None) -> None:
    """Require the original committed value."""
    assert observed == original, "Observer lost identity"


@hyp.given(st.binary())
def test_hash_identity(value: bytes) -> None:
    """References retain only a deterministic content hash."""
    import hashlib

    assert Digest.of(value).value == hashlib.sha256(value).digest(), (
        "Digest algorithm changed"
    )
