"""Recover immutable work after a writer exits."""

import typing as typ

import pytest

from khufu.adapters.ledger import ledger
from khufu.adapters.ledger_location import resolve
from khufu.domain import ledger as m
from tests.ledger_worker import publish, run_writer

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
        payloads = {resolve(objects, digest) for digest in refs}
        assert payloads == {b"report", b"log"}, "Incomplete evidence"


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


def test_recover_missing_resource(tmp_path: Path) -> None:
    """Losing an inventory object must not erase the reviewed job or plan."""
    publish(tmp_path)
    objects = tmp_path / "objects"
    env, resource, plan, identity = map(
        m.Digest.of, (b"env", b"resource", b"plan", b"job")
    )
    job = m.Job(identity, plan, env)
    item = m.Inventory(resource, env)
    path = objects / resource.value.hex()
    path.unlink()
    with ledger(tmp_path) as recovered:
        rows = recovered.owned(m.Inventory, job.environment)
        assert rows == (item,), "Missing object silently erased ownership"
        with pytest.raises(m.LedgerError, match="object unavailable"):
            resolve(objects, item.resource)
        assert resolve(objects, job.plan) == b"plan", "Intact plan unavailable"
        assert recovered.lookup(m.Job, job.job) == job, "Job metadata changed"
