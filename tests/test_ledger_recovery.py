"""Recover immutable work after a writer exits."""

import typing as typ

import pytest

from khufu.adapters.ledger import ledger
from khufu.adapters.ledger_location import resolve
from khufu.domain import ledger as m
from tests.ledger_worker import run_writer

if typ.TYPE_CHECKING:
    from pathlib import Path


def test_recover(tmp_path: Path) -> None:
    """Require enumeration from only a known job, with verifiable objects."""
    run_writer(tmp_path)
    objects = tmp_path / "objects"
    with ledger(tmp_path) as store:
        job = store.lookup(m.Job, m.Digest.of(b"job"))
        assert job is not None, "Submitted job missing"
        assert store.owned(m.Plan, job.environment) == (
            m.Plan(job.plan, job.environment),
        ), "Plan scope leaked"
        (resource,) = store.owned(m.Inventory, job.environment)
        assert resolve(objects, resource.resource) == b"resource", (
            "Resource unavailable"
        )
        assert resolve(objects, job.plan) == b"plan", "Plan unavailable"
        events = store.events(job.job)
        assert [event.kind for event in events] == [
            m.EventKind.INTENT,
            m.EventKind.OUTCOME,
        ], "Event order changed"
        assert store.lookup(m.Event, events[0].event) == events[0], "Typed event lost"
        assert not store.events(m.Digest.of(b"unknown")), "Unrelated events visible"


def test_corrupt_reference(tmp_path: Path) -> None:
    """Never use altered bytes as the reviewed object."""
    digest = m.Digest.of(b"expected")
    path = tmp_path / digest.value.hex()
    with pytest.raises(m.LedgerError, match="unavailable"):
        resolve(tmp_path, digest)
    path.touch(mode=0o600)
    path.write_bytes(b"unexpected")
    with pytest.raises(m.LedgerError, match="mismatch"):
        resolve(tmp_path, digest)
