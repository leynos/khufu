"""Recover immutable work after a writer exits."""

import multiprocessing as mp
import typing as typ

import pytest

from khufu.adapters.ledger import ledger
from khufu.adapters.ledger_location import resolve
from khufu.application.ledger import append
from khufu.domain import ledger as m

if typ.TYPE_CHECKING:
    from pathlib import Path


def _publish(path: Path) -> None:
    """Commit a graph with two events before closing the writer."""
    objects = path / "objects"
    objects.mkdir(mode=0o700)
    for payload in (b"plan", b"resource"):
        target = objects / m.Digest.of(payload).value.hex()
        target.touch(mode=0o600)
        target.write_bytes(payload)
    env, plan, job, step, resource = map(
        m.Digest.of, (b"env", b"plan", b"job", b"step", b"resource")
    )
    other = m.Digest.of(b"other")
    with ledger(path) as store:
        append(
            store,
            m.Environment(env),
            m.Plan(plan, env),
            m.Inventory(resource, env),
            m.Job(job, plan, env),
            m.Step(step, job),
            m.Event(m.Digest.of(b"first"), step, m.EventKind.INTENT),
            m.Event(m.Digest.of(b"second"), step, m.EventKind.OUTCOME),
            m.Environment(other),
            m.Inventory(other, other),
            m.Plan(other, other),
        )


def test_recover(tmp_path: Path) -> None:
    """Require enumeration from only a known job, with verifiable objects."""
    writer = mp.get_context("spawn").Process(target=_publish, args=(tmp_path,))
    writer.start()
    writer.join(20)
    assert writer.exitcode == 0, "Writer failed to commit"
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
