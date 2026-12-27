"""Crash controls for the submission and worker transaction boundaries."""

import contextlib
import sqlite3
import typing as typ
from unittest import mock

import pytest

from khufu.adapters.ledger import ledger
from khufu.application.jobs import recover
from khufu.application.ledger import append
from khufu.application.submission import submit
from khufu.application.supervision import claim, finalize, supervise
from khufu.domain.jobs import State
from khufu.domain.ledger import Digest, Environment, Plan
from khufu.domain.submission import Manager, Refusal, Request
from khufu.domain.supervision import Attempt, Observation, Start, Stop, Verdict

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
        self.reply = Start.UNCERTAIN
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

    def start(self, attempt: Attempt) -> Start:
        """Reopen storage at dispatch to prove both commits precede it.

        Returns
        -------
        Start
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


def test_lost_reply_and_collection(host: ManagerFixture) -> None:
    """Never adopt by name, replay dispatch or replace a terminal event."""
    host.seen = _ACTIVE
    with ledger(host.path) as store:
        assert _launch(store, host) is Verdict.ORPHAN, "Adopted by name"
        (attempt,) = host.calls
        foreign = "b" * 32
        assert not claim(store, attempt, foreign, host.seen), "Foreign claim"
        assert claim(store, attempt, _ID, host.seen), "Verified worker refused"
        assert not claim(store, attempt, _ID, host.seen), "Duplicate worker claimed"
        assert _launch(store, host) is Verdict.LIVE, "Live worker not recognized"
        event = Stop("success", "0")
        stale = Attempt(attempt.job, 2)
        assert not finalize(store, attempt, foreign, event), "Foreign finalizer"
        assert not finalize(store, stale, _ID, event), "Stale finalizer"
        assert finalize(store, attempt, _ID, event), "Finalizer rejected"
        assert finalize(store, attempt, _ID, event), "Duplicate event rejected"
        missing = Stop(None, None)
        assert not finalize(store, attempt, _ID, missing), "Overwrote result"
        host.seen = _ABSENT
    with ledger(host.path) as reopened:
        assert _launch(reopened, host) is Verdict.COMPLETE, "Collection erased outcome"
        assert len(host.calls) == 1, "Dispatched twice"


def test_lost_finalizer(host: ManagerFixture) -> None:
    """A missing stop event and a partial one both preclude success."""
    with ledger(host.path) as store:
        assert _launch(store, host) is Verdict.UNKNOWN, "Missing unit accepted"
        (attempt,) = host.calls
        assert claim(store, attempt, _ID, _ACTIVE), "Start refused"
        assert _launch(store, host) is Verdict.UNKNOWN, "Guessed missing stop result"
        assert finalize(store, attempt, _ID, Stop(None, None)), "Lost partial evidence"
        assert _launch(store, host) is Verdict.UNKNOWN, "Guessed absent status"
        success = Stop("success", "0")
        assert not finalize(store, attempt, _ID, success), "Replaced missing fields"


def test_replay_before_dispatch(host: ManagerFixture) -> None:
    """A crash between receipt and dispatch does not authorize a second start."""
    with ledger(host.path) as store:
        receipt = submit(store, _REQUEST, _OWNER, _OWNER)
        assert not isinstance(receipt, Refusal), "Reservation failed"
        observed = Attempt(receipt.job.job)
        host.calls.append(observed)
        assert _launch(store, host) is Verdict.UNKNOWN, "Guessed outcome"
        assert host.calls == [observed], "Replayed dispatch after crash"
        assert store.worker(observed.job) is None, "Invented a service"


def test_migration(host: ManagerFixture) -> None:
    """Preserve v2 rows across the additive migration and a second open."""
    with contextlib.closing(sqlite3.connect(host.path / "ledger.db")) as db:
        db.execute("DROP TABLE image_receipts")
        db.execute("DROP TABLE controls")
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


def test_late_denial_cannot_overwrite_worker(host: ManagerFixture) -> None:
    """A committed finalizer outranks a contradictory late transport reply."""

    def finish_before_reply(attempt: Attempt) -> Start:
        """Publish the outcome before the client observes collection.

        Returns
        -------
        Start
            A deliberately stale failure response.
        """
        host.calls.append(attempt)
        with ledger(host.path) as worker:
            assert claim(worker, attempt, _ID, _ACTIVE), "Start not durable"
            stop = Stop("exit-code", "4")
            assert finalize(worker, attempt, _ID, stop), "Stop not durable"
        return Start.DENIED

    with (
        ledger(host.path) as store,
        mock.patch.object(host, "start", side_effect=finish_before_reply),
    ):
        assert _launch(store, host) is Verdict.STOPPED, "Late denial won"
        assert _launch(store, host) is Verdict.STOPPED, "Replay lost outcome"
        (attempt,) = host.calls
        assert store.history(attempt.job) == (State.RUNNING,), "Invented a failure"
