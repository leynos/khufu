"""Model direct Helm admission independently of target and lock qualification."""

import dataclasses as dc

import pytest
from hypothesis import given
from hypothesis import strategies as st

from khufu.domain.ledger import Digest
from khufu.domain.releases import Observation, Release, Revision, permits

_TARGET = Release(Digest.of(b"preview"), "sandbox", "reports", "ghillie")
_EXECUTOR = Digest.of(b"direct worker")
_LEDGER = Revision(_TARGET, _EXECUTOR, 3, Digest.of(b"chart"), Digest.of(b"image"))
_SEEN = Observation(_TARGET, 3, _EXECUTOR, flux_absent=True)
_EMPTY = Observation(_TARGET, 0, None, flux_absent=True)


def test_install_and_upgrade() -> None:
    """Only proven absence or corroborated ownership admits an operation."""
    assert permits(_TARGET, _EXECUTOR, None, _EMPTY), "New release refused"
    assert permits(_TARGET, _EXECUTOR, _LEDGER, _SEEN), "Upgrade refused"


@pytest.mark.parametrize(
    ("record", "live"),
    [
        (None, None),
        (None, _SEEN),
        (_LEDGER, _EMPTY),
        (None, dc.replace(_EMPTY, flux_absent=False)),
        (_LEDGER, dc.replace(_SEEN, flux_absent=False)),
        (_LEDGER, dc.replace(_SEEN, executor=None)),
        (_LEDGER, dc.replace(_SEEN, revision=2)),
        (None, dc.replace(_EMPTY, executor=_EXECUTOR)),
        (_LEDGER, dc.replace(_SEEN, executor=Digest.of(b"foreign"))),
    ],
)
def test_refuse(record: Revision | None, live: Observation | None) -> None:
    """Missing, label-only, stale or dual reconciliation evidence must fail."""
    assert not permits(_TARGET, _EXECUTOR, record, live), "Unsafe admission"


@given(st.binary())
def test_foreign_executor(suffix: bytes) -> None:
    """Even matching live and recorded evidence cannot authorize a different worker."""
    foreign = Digest.of(b"other" + suffix)
    assert not permits(_TARGET, foreign, _LEDGER, _SEEN), "Foreign upgrade"


@pytest.mark.parametrize("field", ["environment", "namespace", "instance", "name"])
@given(st.text(min_size=1, max_size=30))
def test_isolation(field: str, suffix: str) -> None:
    """A changed component in either observation invalidates the association."""
    value = (
        Digest.of(suffix.encode() + b"!") if field == "environment" else "new" + suffix
    )
    other = dc.replace(_TARGET, **{field: value})
    ledger = dc.replace(_LEDGER, release=other)
    seen = dc.replace(_SEEN, release=other)
    assert not permits(_TARGET, _EXECUTOR, ledger, _SEEN), "Wrong ledger scope"
    assert not permits(_TARGET, _EXECUTOR, _LEDGER, seen), "Wrong client scope"
    assert not permits(other, _EXECUTOR, _LEDGER, _SEEN), "Wrong request scope"


def test_incomplete_scope() -> None:
    """Matching empty scopes cannot identify the release being installed."""
    target = dc.replace(_TARGET, instance=" ")
    live = dc.replace(_EMPTY, release=target)
    assert not permits(target, _EXECUTOR, None, live), "Unscoped install"
