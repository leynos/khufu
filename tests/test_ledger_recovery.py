"""Recover a writer's durable graph and verify referenced objects.

The ledger worker supplies a committed graph. Independent queries discover
its pending steps, ordered events and evidence without external indexes.
"""

import typing as typ
from functools import partial

import pytest

from khufu.adapters.ledger import read_ledger
from khufu.adapters.ledger_location import read_object
from khufu.application.ledger import resolve
from khufu.domain import ledger as m
from tests.ledger_worker import publish, run_writer

if typ.TYPE_CHECKING:
    from pathlib import Path


def test_recover(tmp_path: Path) -> None:
    """Require enumeration from only a known job, with verifiable objects."""
    run_writer(tmp_path)
    objects = tmp_path / "objects"
    read = partial(read_object, objects)
    with read_ledger(tmp_path) as store:
        job = store.lookup(m.Job, m.Digest.of(b"job"))
        assert job is not None, "Submitted job missing"
        assert store.owned(m.Plan, job.environment) == (
            m.Plan(job.plan, job.environment),
        ), "Plan scope leaked"
        (resource,) = store.owned(m.Inventory, job.environment)
        assert resolve(read, resource.resource) == b"resource", "Resource unavailable"
        assert resolve(read, job.plan) == b"plan", "Plan unavailable"
        events = store.events(job.job)
        assert [event.kind for event in events] == [
            m.EventKind.INTENT,
            m.EventKind.OUTCOME,
        ], "Event order changed"
        assert store.lookup(m.Event, events[0].event) == events[0], "Typed event lost"
        assert not store.events(m.Digest.of(b"unknown")), "Unrelated events visible"
        steps = store.steps(job.job)
        assert {step.job for step in steps} == {job.job}, "Unrelated job visible"
        pending = {step.step for step in steps} - {event.step for event in events}
        assert pending == {m.Digest.of(b"waiting")}, "Unstarted step lost"
        assert not store.artefacts(events[0].event), "Evidence leaked across events"
        evidence = store.artefacts(events[1].event)
        refs = [row.digest for row in evidence]
        assert refs == sorted(refs, key=lambda ref: ref.value), (
            "Unstable evidence order"
        )
        assert {row.event for row in evidence} == {events[1].event}, "Wrong event"
        payloads = {resolve(read, digest) for digest in refs}
        assert payloads == {b"report", b"log"}, "Incomplete evidence"


def test_corrupt_reference(tmp_path: Path) -> None:
    """Never use altered bytes as the reviewed object."""
    digest = m.Digest.of(b"expected")
    path = tmp_path / digest.value.hex()
    with pytest.raises(m.LedgerError, match="unavailable"):
        resolve(partial(read_object, tmp_path), digest)
    path.touch(mode=0o600)
    path.write_bytes(b"unexpected")
    with pytest.raises(m.LedgerError, match="mismatch"):
        resolve(partial(read_object, tmp_path), digest)


def test_recover_missing_resource(tmp_path: Path) -> None:
    """Losing an inventory object must not erase the reviewed job or plan."""
    publish(tmp_path)
    objects = tmp_path / "objects"
    read = partial(read_object, objects)
    env, resource, plan, identity = map(
        m.Digest.of, (b"env", b"resource", b"plan", b"job")
    )
    job = m.Job(identity, plan, env)
    item = m.Inventory(resource, env)
    path = objects / resource.value.hex()
    path.unlink()
    with read_ledger(tmp_path) as recovered:
        rows = recovered.owned(m.Inventory, job.environment)
        assert rows == (item,), "Missing object silently erased ownership"
        with pytest.raises(m.LedgerError, match="object unavailable"):
            resolve(read, item.resource)
        assert resolve(read, job.plan) == b"plan", "Intact plan unavailable"
        assert recovered.lookup(m.Job, job.job) == job, "Job metadata changed"


def test_object_ancestry(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Relative and traversing references cannot bypass repository ancestors."""
    (tmp_path / ".git").touch()
    nested = tmp_path / "subdirectory"
    objects = nested / "objects"
    objects.mkdir(mode=0o700, parents=True)
    reference = m.Digest.of(b"object")
    target = objects / reference.value.hex()
    target.touch(mode=0o600)
    target.write_bytes(b"object")
    read = partial(read_object, objects)
    monkeypatch.chdir(nested)
    with pytest.raises(m.LedgerError, match="invalid ledger path"):
        resolve(partial(read_object, objects.relative_to(nested)), reference)
    with pytest.raises(m.LedgerError, match="invalid ledger path"):
        resolve(partial(read_object, objects / ".." / "objects"), reference)
    with pytest.raises(m.LedgerError, match="repository"):
        resolve(read, reference)


def test_substitute_reader() -> None:
    """An injected source cannot override the expected content identity."""
    expected = m.Digest.of(b"reviewed")
    data = {expected: b"reviewed"}
    assert resolve(data.__getitem__, expected) == b"reviewed", "Reader ignored"
    data[expected] = b"changed"
    with pytest.raises(m.LedgerError, match="object mismatch"):
        resolve(data.__getitem__, expected)
