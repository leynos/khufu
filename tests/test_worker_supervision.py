"""Crash controls for the submission and worker transaction boundaries."""

import contextlib
import sqlite3
import typing as typ
from unittest import mock

import pytest

from khufu.adapters.ledger import ledger
from khufu.application.jobs import recover
from khufu.application.ledger import append
from khufu.application.supervision import claim, finalize, supervise
from khufu.domain.jobs import State
from khufu.domain.ledger import Digest, Environment, Plan
from khufu.domain.submission import Manager, Mode, Refusal, Request
from khufu.domain.supervision import (
    Accepted,
    Attempt,
    Observation,
    Start,
    Stop,
    Verdict,
)
from tests.ledger_refusal import remove_worker_extensions

if typ.TYPE_CHECKING:
    from pathlib import Path

    from khufu.ports.supervision import WorkerStore

_ID = "a" * 32
_ENV = Digest(b"episodic")
_OWNER = Manager(_ENV, 1001)
_REQUEST = Request(Plan(Digest(b"image"), _ENV), ("run", "create"), Digest(b"key"))
_ACTIVE = Observation("loaded", "active", "success", _ID)
_ABSENT = Observation("not-found", "inactive", "success", "")


class ManagerFixture:
    """Observe commit order over an independent database connection."""

    def __init__(self, path: Path) -> None:
        """Begin with a reachable manager but no service."""
        self.path = path
        self.owner: Manager | None = _OWNER
        self.reply: Start | Accepted = Start.UNCERTAIN
        self.seen = _ABSENT
        self.calls: list[Attempt] = []

    def probe(self, environment: Digest) -> Manager | None:
        """Return the chosen host evidence.

        Returns
        -------
        Manager | None
            Available owner.
        """
        assert environment == _ENV, "Wrong manager environment"
        return self.owner

    def start(self, attempt: Attempt) -> Start | Accepted:
        """Reopen storage at dispatch to prove both commits precede it.

        Returns
        -------
        Start | Accepted
            Configured reply.
        """
        self.calls.append(attempt)
        with ledger(self.path) as reader:
            worker = reader.worker(attempt.job)
            assert worker, "Uncommitted dispatch"
            assert worker.attempt == attempt, "Wrong worker attempt"
            state = recover(reader, attempt.job).state
            assert state is State.QUEUED, "Worker ran before start"
        return self.reply

    def inspect(self, attempt: Attempt) -> Observation:
        """Read a fixed observation for the selected attempt only.

        Returns
        -------
        Observation
            Selected service state.
        """
        assert attempt == self.calls[0], "Unexpected inspection"
        return self.seen


@pytest.fixture
def host(tmp_path: Path) -> ManagerFixture:
    """Register the frozen plan before each independent submission.

    Returns
    -------
    ManagerFixture
        Prepared local host.
    """
    with ledger(tmp_path) as store:
        append(store, Environment(_ENV), _REQUEST.plan)
    return ManagerFixture(tmp_path)


def _launch(store: WorkerStore, host: ManagerFixture) -> Verdict | Refusal:
    """Submit one fixed request against the configured manager.

    Returns
    -------
    Verdict | Refusal
        Result of a single submission.
    """
    return supervise(store, host, _REQUEST, _OWNER)


def test_missing_manager_prevents_reservation(host: ManagerFixture) -> None:
    """A later valid submission must still create the original job."""
    with ledger(host.path) as store:
        host.owner = None
        result = _launch(store, host)
        assert result is Refusal.USER_MANAGER_UNAVAILABLE, "Wrong failure class"
        assert not host.calls, "Start attempted before probe"
        host.owner = _OWNER
        assert _launch(store, host) is Verdict.UNKNOWN, "Lost reply was classified"
        assert len(host.calls) == 1, "Missing fresh start"


def test_denial_follows_legal_path(host: ManagerFixture) -> None:
    """A definite rejection with no unit closes only the queued attempt."""
    host.reply = Start.DENIED
    with ledger(host.path) as store:
        assert _launch(store, host) is Verdict.DENIED, "Denial was lost"
        expected = (State.INTERRUPTED, State.RECONCILING, State.FAILED)
        assert store.history(host.calls[0].job) == expected, "Illegal state history"
        assert _launch(store, host) is Verdict.DENIED, "Denial not durable"
        assert len(host.calls) == 1, "Retried denied service"


def test_accepted_reply_and_collection(host: ManagerFixture) -> None:
    """Never adopt by name, replay dispatch or replace a terminal event."""
    host.seen = _ACTIVE
    host.reply = Accepted(_ID)
    with ledger(host.path) as store:
        assert _launch(store, host) is Verdict.UNKNOWN, "Worker has not claimed"
        (attempt,) = host.calls
        foreign = "b" * 32
        assert not claim(store, attempt, foreign, host.seen), "Foreign claim"
        assert claim(store, attempt, _ID, host.seen), "Verified worker refused"
        assert not claim(store, attempt, _ID, host.seen), "Duplicate worker claimed"
        assert _launch(store, host) is Verdict.LIVE, "Live worker not recognized"
        event = Stop("success", "0", "c" * 32)
        stale = Attempt(attempt.job, 2)
        assert not finalize(store, attempt, foreign, event), "Foreign finalizer"
        assert not finalize(store, stale, _ID, event), "Stale finalizer"
        assert finalize(store, attempt, _ID, event), "Finalizer rejected"
        assert finalize(store, attempt, _ID, event), "Duplicate event rejected"
        other = Stop("success", "0", "d" * 32)
        assert not finalize(store, attempt, _ID, other), "Different event replayed"
        missing = Stop(None, None, "c" * 32)
        assert not finalize(store, attempt, _ID, missing), "Overwrote result"
        host.seen = _ABSENT
    with ledger(host.path) as reopened:
        assert _launch(reopened, host) is Verdict.COMPLETE, "Collection erased outcome"
        assert len(host.calls) == 1, "Dispatched twice"


@pytest.fixture
def claimed(host: ManagerFixture) -> Attempt:
    """Start an authenticated service through the same submission path.

    Returns
    -------
    Attempt
        The independently verified running attempt.
    """
    host.reply = Accepted(_ID)
    host.seen = _ACTIVE
    with ledger(host.path) as store:
        assert _launch(store, host) is Verdict.UNKNOWN, "Unclaimed worker accepted"
        (attempt,) = host.calls
        assert claim(store, attempt, _ID, _ACTIVE), "Start refused"
    return attempt


def test_lost_finalizer(host: ManagerFixture, claimed: Attempt) -> None:
    """A missing stop event and a partial one both preclude success."""
    attempt = claimed
    with ledger(host.path) as store:
        host.seen = _ABSENT
        assert _launch(store, host) is Verdict.UNKNOWN, "Guessed missing stop result"
        assert recover(store, attempt.job).state is State.INTERRUPTED, "Still running"
        partial = Stop(None, None, "e" * 32)
        assert finalize(store, attempt, _ID, partial), "Lost partial evidence"
        assert _launch(store, host) is Verdict.UNKNOWN, "Guessed absent status"
        success = Stop("success", "0", "e" * 32)
        assert not finalize(store, attempt, _ID, success), "Replaced missing fields"


def test_migration(host: ManagerFixture) -> None:
    """Preserve v2 rows across the additive migration and a second open."""
    with contextlib.closing(sqlite3.connect(host.path / "ledger.db")) as db:
        db.execute("DROP TABLE execution_modes")
        remove_worker_extensions(db)
        db.execute("DROP TABLE workers")
        db.execute("PRAGMA user_version=2")
    with ledger(host.path) as migrated:
        assert _launch(migrated, host) is Verdict.UNKNOWN, "Lost registered plan"
    with ledger(host.path) as reopened:
        assert reopened.worker(host.calls[0].job), "Lost migrated dispatch"


def test_unregistered_plan_stays_a_refusal(host: ManagerFixture) -> None:
    """A missing frozen plan must not reach unit dispatch or inspection."""
    request = Request(
        Plan(Digest(b"unregistered"), _ENV), _REQUEST.operation, _REQUEST.key
    )
    with ledger(host.path) as store:
        result = supervise(store, host, request, _OWNER)
        assert result is Refusal.PLAN_NOT_FOUND, "Missing plan misclassified"
        assert not host.calls, "Started an unregistered plan"


@pytest.mark.parametrize("reply", [Start.DENIED, Accepted("f" * 32)])
def test_late_reply_cannot_overwrite_worker(
    host: ManagerFixture, reply: Start | Accepted
) -> None:
    """A committed finalizer outranks a contradictory late transport reply."""

    def finish_before_reply(attempt: Attempt) -> Start | Accepted:
        """Publish the outcome before the client observes collection.

        Returns
        -------
        Start | Accepted
            A deliberately stale launch response.
        """
        host.calls.append(attempt)
        with ledger(host.path) as worker:
            from khufu.domain.supervision import Worker

            with worker.transaction():
                worker.save_worker(Worker(attempt, _ID))
            assert claim(worker, attempt, _ID, _ACTIVE), "Start not durable"
            stop = Stop("exit-code", "4", "c" * 32)
            assert finalize(worker, attempt, _ID, stop), "Stop not durable"
        return reply

    with (
        ledger(host.path) as store,
        mock.patch.object(host, "start", side_effect=finish_before_reply),
    ):
        assert _launch(store, host) is Verdict.STOPPED, "Late response won"
        assert _launch(store, host) is Verdict.STOPPED, "Replay lost outcome"
        (attempt,) = host.calls
        history = store.history(attempt.job)
        assert history == (State.RUNNING, State.INTERRUPTED), "Lost interruption"


def test_foreign_service_cannot_self_claim(host: ManagerFixture) -> None:
    """Matching name, cgroup and manager identity alone cannot grant ownership."""
    host.seen = _ACTIVE
    with ledger(host.path) as store:
        assert _launch(store, host) is Verdict.ORPHAN, "Adopted by name"
        (attempt,) = host.calls
        assert not claim(store, attempt, _ID, host.seen), "Foreign service claimed"
        assert recover(store, attempt.job).state is State.QUEUED, "Foreign work ran"


def test_previous_worker_schema(host: ManagerFixture, claimed: Attempt) -> None:
    """Reopen a v3 service record without inventing a finalizer event."""
    attempt = claimed
    with contextlib.closing(sqlite3.connect(host.path / "ledger.db")) as db:
        db.execute("DROP TABLE execution_modes")
        remove_worker_extensions(db)
        db.execute("PRAGMA user_version=3")
    event = Stop("signal", "TERM", "b" * 32)
    with ledger(host.path) as migrated:
        assert finalize(migrated, attempt, _ID, event), "Lost historical invocation"
    with ledger(host.path) as reopened:
        assert finalize(reopened, attempt, _ID, event), "Lost event across reopen"
        different = Stop("signal", "TERM", "a" * 32)
        assert not finalize(reopened, attempt, _ID, different), "Wrong event"
        recovered = recover(reopened, attempt.job)
        assert recovered.state is State.INTERRUPTED, "False success"


def test_mismatched_start_receipt(host: ManagerFixture) -> None:
    """A later service reusing the accepted name cannot claim the old job."""
    host.reply = Accepted("f" * 32)
    host.seen = _ACTIVE
    with ledger(host.path) as store:
        assert _launch(store, host) is Verdict.ORPHAN, "Foreign service accepted"
        (attempt,) = host.calls
        assert not claim(store, attempt, _ID, _ACTIVE), "Ignored start identity"
        forged = Stop("success", "0", "c" * 32)
        assert not finalize(store, attempt, _ID, forged), "Forged stop"


def test_failed_service_without_finalizer(
    host: ManagerFixture, claimed: Attempt
) -> None:
    """A failed unit owned by the worker must not leave the job running."""
    host.seen = Observation("loaded", "failed", "signal", _ID)
    with ledger(host.path) as store:
        assert _launch(store, host) is Verdict.UNKNOWN, "Invented a service result"
        assert recover(store, claimed.job).state is State.INTERRUPTED, "Lost failure"
        anonymous = Stop("signal", "KILL")
        assert not finalize(store, claimed, _ID, anonymous), "Missing event"
        assert recover(store, claimed.job).state is State.INTERRUPTED, "State changed"


def test_replacement_during_inspection(host: ManagerFixture, claimed: Attempt) -> None:
    """An old absence observation cannot interrupt the replacement attempt."""
    from khufu.domain.supervision import Worker

    replacement = Worker(Attempt(claimed.job, 2), "f" * 32)
    host.seen = _ABSENT
    with ledger(host.path) as store:
        read = store.worker

        def interleave(job: Digest) -> Worker | None:
            """Replace the worker after the observer sees the original row.

            Returns
            -------
            Worker | None
                The snapshot before the transition.
            """
            previous = read(job)
            if previous and previous.attempt == claimed:
                with ledger(host.path) as writer, writer.transaction():
                    writer.save_worker(replacement)
            return previous

        with mock.patch.object(store, "worker", side_effect=interleave):
            assert _launch(store, host) is Verdict.UNKNOWN, "Stale loss trusted"
        assert store.worker(claimed.job) == replacement, "Replacement not exercised"
        assert recover(store, claimed.job).state is State.RUNNING, "Stale interruption"


@pytest.mark.parametrize("recorded", [False, True])
def test_claim_during_absence(host: ManagerFixture, *, recorded: bool) -> None:
    """A claim between inspection and reconciliation invalidates prior absence."""
    from khufu.domain.supervision import Worker

    host.reply = Accepted(_ID) if recorded else Start.UNCERTAIN
    host.seen = _ACTIVE if recorded else _ABSENT
    with ledger(host.path) as store:
        assert _launch(store, host) is Verdict.UNKNOWN, "Unexpected initial claim"
        (attempt,) = host.calls

        def delayed_absence(task: Attempt) -> Observation:
            """Return the earlier observation only after a competing claim.

            Returns
            -------
            Observation
                Absence before dispatch or claim.
            """
            with ledger(host.path) as worker:
                if not recorded:
                    with worker.transaction():
                        worker.save_worker(Worker(task, _ID))
                assert claim(worker, task, _ID, _ACTIVE), "Competing claim failed"
            return _ABSENT

        with mock.patch.object(host, "inspect", side_effect=delayed_absence):
            assert _launch(store, host) is Verdict.UNKNOWN, "Stale observation trusted"
        assert store.history(attempt.job) == (State.RUNNING,), "Live job interrupted"


def test_denial_without_inspection(host: ManagerFixture) -> None:
    """Persist refusal before an unavailable inspection and reconcile on replay."""
    host.reply = Start.DENIED
    with (
        ledger(host.path) as store,
        mock.patch.object(host, "inspect", return_value=None),
    ):
        assert _launch(store, host) is Verdict.UNKNOWN, "Unavailable treated as absent"
    (attempt,) = host.calls
    with ledger(host.path) as reader:
        host.seen = _ACTIVE
        assert _launch(reader, host) is Verdict.ORPHAN, "Foreign service accepted"
        assert not reader.history(attempt.job), "Foreign service caused a transition"
        host.seen = _ABSENT
        assert _launch(reader, host) is Verdict.DENIED, "Definite denial lost"
        assert recover(reader, attempt.job).state is State.FAILED, "Denial unresolved"
        assert len(host.calls) == 1, "Denied start retried"


def test_foreground_replay(host: ManagerFixture) -> None:
    """Restored manager access cannot transfer a job to a transient unit."""
    with ledger(host.path) as store:
        job = store.new_job_id()
        with store.transaction():
            store.reserve_submission(_REQUEST, job, Mode.FOREGROUND)
        assert _launch(store, host) is Verdict.UNKNOWN, "Invented a service outcome"
        assert not host.calls, "Created an additional execution"
        assert store.worker(job) is None, "Inserted a service for foreground work"
