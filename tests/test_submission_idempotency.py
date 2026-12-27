"""Scoped submission and failure boundaries without worker dispatch.

Check khufu.application.submission against an independent database reader.
"""

import dataclasses as dc
from pathlib import Path
from unittest import mock

import pytest
from pytest_bdd import given, scenario, then, when

from khufu.adapters.ledger import ledger
from khufu.application.jobs import recover
from khufu.application.submission import submit
from khufu.domain import ledger as m
from khufu.domain.jobs import State
from khufu.domain.ledger import Digest
from khufu.domain.submission import Manager, Receipt, Refusal
from tests.submission_fixture import MANAGER, REQUEST, seed, snapshot


def test_lost_reply(tmp_path: Path) -> None:
    """A lost acknowledgement cannot create another queued job."""
    with ledger(tmp_path) as store:
        seed(store)
        initial = submit(store, REQUEST, MANAGER, MANAGER)
        assert isinstance(initial, Receipt), "No durable receipt"
        assert initial.created, "No durable receipt"
    before = snapshot(tmp_path)
    with ledger(tmp_path) as reader:
        replay = submit(reader, REQUEST, MANAGER, MANAGER)
        assert isinstance(replay, Receipt), "Unexpected insert"
        assert not replay.created, "Unexpected insert"
        assert replay.job == initial.job, "Replayed another job"
        assert recover(reader, replay.job.job).state is State.QUEUED, "Job advanced"
        changed = dc.replace(
            REQUEST, plan=dc.replace(REQUEST.plan, plan=Digest.of(b"other"))
        )
        conflict = submit(reader, changed, MANAGER, MANAGER)
        assert conflict is Refusal.IDEMPOTENCY_CONFLICT, "Wrong conflict"
    assert snapshot(tmp_path) == before, "Replay or conflict mutated history"


@pytest.mark.parametrize(
    "manager",
    [
        None,
        dc.replace(MANAGER, uid=1001),
        dc.replace(MANAGER, environment=Digest.of(b"other")),
    ],
)
def test_precondition(manager: Manager | None, tmp_path: Path) -> None:
    """The host prerequisite precedes any storage operation."""
    with ledger(tmp_path) as store:
        seed(store)
        before = snapshot(tmp_path)
        with mock.patch.object(store, "transaction", side_effect=AssertionError):
            failure = submit(store, REQUEST, MANAGER, manager)
        assert failure is Refusal.USER_MANAGER_UNAVAILABLE, "Wrong prerequisite error"
        assert snapshot(tmp_path) == before, "Manager refusal wrote ledger"


def test_atomic_mapping(tmp_path: Path) -> None:
    """Fail after inserting a job and verify rollback from another connection."""
    with ledger(tmp_path) as store:
        seed(store)
        before = snapshot(tmp_path)
        insert = store.insert

        def fail_mapping(record: m.Record) -> None:
            """Inject failure only at the second write.

            Raises
            ------
            LedgerError
                When the mapping is about to be written.
            """
            if isinstance(record, m.Idempotency):
                assert store.lookup(m.Job, record.job) is not None, (
                    "Did not reach job insertion"
                )
                raise m.LedgerError
            insert(record)

        with mock.patch.object(store, "insert", side_effect=fail_mapping):
            result = submit(store, REQUEST, MANAGER, MANAGER)
        assert result is Refusal.LEDGER_FAILURE, "Wrong rollback error"
    assert snapshot(tmp_path) == before, "Orphaned job survived rollback"


def test_key_collision_reread(tmp_path: Path) -> None:
    """A stale first read must roll back the losing job before replay."""
    with ledger(tmp_path) as store:
        seed(store)
        original = submit(store, REQUEST, MANAGER, MANAGER)
        assert isinstance(original, Receipt), "Original job was not created"
        before = snapshot(tmp_path)
        lookup = store.lookup
        missed = False

        def stale[T: m.Record](kind: type[T], *ids: Digest) -> T | None:
            """Emulate a one-time miss.

            Returns
            -------
            T | None
                A stale mapping once, then actual rows.
            """
            nonlocal missed
            if kind is m.Idempotency and not missed:
                missed = True
                return None
            return lookup(kind, *ids)

        with mock.patch.object(store, "lookup", side_effect=stale):
            replay = submit(store, REQUEST, MANAGER, MANAGER)
        assert missed, "Collision skipped reread"
        assert replay == Receipt(original.job, created=False), (
            "Collision skipped reread"
        )
    assert snapshot(tmp_path) == before, "Losing job persisted"


def test_contention_and_integrity(tmp_path: Path) -> None:
    """Distinguish a busy writer from a collision without a matching key."""
    with ledger(tmp_path) as store, ledger(tmp_path) as owner:
        seed(store)
        with owner.transaction():
            busy = submit(store, REQUEST, MANAGER, MANAGER)
        assert busy is Refusal.LEDGER_BUSY, "Wrong busy status"
        with mock.patch.object(store, "insert", side_effect=m.LedgerUniqueError):
            integrity = submit(store, REQUEST, MANAGER, MANAGER)
        assert integrity is Refusal.LEDGER_INTEGRITY, "Unrelated collision replayed"


def test_unknown_plan(tmp_path: Path) -> None:
    """An unregistered digest cannot create work."""
    with ledger(tmp_path) as store:
        result = submit(store, REQUEST, MANAGER, MANAGER)
        assert result is Refusal.PLAN_NOT_FOUND, "Unknown plan accepted"


def test_scopes(tmp_path: Path) -> None:
    """Vary exactly one component of the identity at a time."""
    from khufu.application.ledger import append

    other = dc.replace(MANAGER, environment=Digest.of(b"other"))
    plan = dc.replace(REQUEST.plan, environment=other.environment)
    with ledger(tmp_path) as store:
        seed(store)
        append(store, m.Environment(other.environment), plan)
        operations = [
            (REQUEST, MANAGER),
            (dc.replace(REQUEST, plan=plan), other),
            (dc.replace(REQUEST, operation=("environment", "create")), MANAGER),
            (dc.replace(REQUEST, key=Digest.of(b"different")), MANAGER),
        ]
        jobs = set()
        for request, manager in operations:
            receipt = submit(store, request, manager, manager)
            assert isinstance(receipt, Receipt), "Scope unexpectedly conflicted"
            jobs.add(receipt.job.job)
        assert len(jobs) == len(operations), "Distinct identities merged"


@pytest.mark.parametrize("role", ["job", "plan"])
def test_broken_reference(tmp_path: Path, role: str) -> None:
    """Never replay a key missing its own job or frozen plan."""
    with ledger(tmp_path) as store:
        seed(store)
        submit(store, REQUEST, MANAGER, MANAGER)
        lookup = store.lookup
        broken = m.Job if role == "job" else m.Plan

        def missing[T: m.Record](kind: type[T], *ids: Digest) -> T | None:
            """Omit the selected record from an otherwise genuine read.

            Returns
            -------
            T | None
                The visible record or a broken reference.
            """
            return None if kind is broken else lookup(kind, *ids)

        with mock.patch.object(store, "lookup", side_effect=missing):
            result = submit(store, REQUEST, MANAGER, MANAGER)
        assert result is Refusal.LEDGER_FAILURE, "Wrong integrity classification"


@pytest.mark.parametrize("uid", [0, -1, True, "1000"])
def test_rootless_manager(uid: int) -> None:
    """Reject a privileged or sentinel identity before persistence."""
    with pytest.raises(ValueError, match="invalid user manager"):
        Manager(MANAGER.environment, uid)


@pytest.mark.parametrize(
    "path", [(), ("run.create",), ("run", "create", "episodic"), ("run", "--create")]
)
def test_reject_ambiguous_path(path: tuple[str, ...]) -> None:
    """Only unambiguous canonical descriptor paths can generate a scope."""
    with pytest.raises(ValueError, match="invalid operation path"):
        _ = dc.replace(REQUEST, operation=path).scope


@scenario(
    str(Path(__file__).with_name("submission.feature")),
    "Repeat an acknowledged request after the caller disconnects",
)
def test_reconnect() -> None:
    """A reconnecting caller needs only the original request."""


@given("a queued request whose reply was lost", target_fixture="committed")
def lost_receipt(tmp_path: Path) -> tuple[m.Job, tuple[str, ...]]:
    """Record an independent observer's view before reconnecting.

    Returns
    -------
    tuple
        Job and history visible to the observer.
    """
    with ledger(tmp_path) as store:
        seed(store)
        reply = submit(store, REQUEST, MANAGER, MANAGER)
        assert isinstance(reply, Receipt), "No initial job"
    return reply.job, snapshot(tmp_path)


@when(
    "the caller submits the same request after reopening the ledger",
    target_fixture="reconnected",
)
def reconnect(tmp_path: Path) -> Receipt | Refusal:
    """Submit without a receipt from the original call.

    Returns
    -------
    Receipt | Refusal
        Result returned by the independent connection.
    """
    with ledger(tmp_path) as reader:
        return submit(reader, REQUEST, MANAGER, MANAGER)


@then("the caller receives the original identity without a new event")
def verify_replay(
    tmp_path: Path,
    committed: tuple[m.Job, tuple[str, ...]],
    reconnected: Receipt | Refusal,
) -> None:
    """Compare the returned receipt with independently observed history."""
    job, history = committed
    assert reconnected == Receipt(job, created=False), "Caller lost original job"
    assert snapshot(tmp_path) == history, "Reconnection altered history"


def test_wrong_plan_environment(tmp_path: Path) -> None:
    """Matching manager evidence cannot authorize a different plan environment."""
    other = dc.replace(MANAGER, environment=Digest.of(b"other"))
    with ledger(tmp_path) as store:
        seed(store)
        before = snapshot(tmp_path)
        with mock.patch.object(store, "transaction", side_effect=AssertionError):
            failure = submit(store, REQUEST, other, other)
        assert failure is Refusal.USER_MANAGER_UNAVAILABLE, "Wrong prerequisite error"
    assert snapshot(tmp_path) == before, "Refusal changed the ledger"


def test_foreign_job(tmp_path: Path) -> None:
    """Reject an inconsistent job while keeping the original plan resolvable."""
    with ledger(tmp_path) as store:
        seed(store)
        first = submit(store, REQUEST, MANAGER, MANAGER)
        assert isinstance(first, Receipt), "Missing initial reservation"
        before = snapshot(tmp_path)
        foreign = dc.replace(first.job, environment=Digest.of(b"other"))
        lookup = store.lookup

        def substitute(kind: type[m.Record], *ids: Digest) -> m.Record | None:
            """Return only the referenced job from a different environment.

            Returns
            -------
            Record | None
                A foreign job or an unchanged mapping or plan.
            """
            return foreign if kind is m.Job else lookup(kind, *ids)

        with mock.patch.object(store, "lookup", side_effect=substitute):
            result = submit(store, REQUEST, MANAGER, MANAGER)
        assert result is Refusal.LEDGER_FAILURE, "Wrong foreign job classification"
    assert snapshot(tmp_path) == before, "Broken reference changed history"


def test_job_identity_source(tmp_path: Path) -> None:
    """Only creation consumes an identity from the injected ledger port."""
    fixed = Digest.of(b"fixed")
    with ledger(tmp_path) as store:
        seed(store)
        with mock.patch.object(store, "new_job_id", return_value=fixed) as source:
            first = submit(store, REQUEST, MANAGER, MANAGER)
            replay = submit(store, REQUEST, MANAGER, MANAGER)
        source.assert_called_once_with()
        job = m.Job(fixed, REQUEST.plan.plan, REQUEST.plan.environment)
        assert first == Receipt(job, created=True), "Ignored supplied identity"
        assert replay == Receipt(job, created=False), "Replay changed identity"
        assert store.lookup(m.Job, fixed) == job, "Persisted a different identity"
