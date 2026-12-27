"""Crash controls for the submission and worker transaction boundaries."""

import contextlib
import sqlite3
import typing as typ

import pytest

from khufu.adapters.ledger import ledger
from khufu.application.jobs import recover
from khufu.application.ledger import append
from khufu.application.submission import submit
from khufu.application.supervision import claim, finalize, supervise
from khufu.domain.jobs import State
from khufu.domain.ledger import Digest, Environment, Plan
from khufu.domain.submission import Manager, Mode, Refusal, Request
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
            assert recover(reader, attempt.job).state is State.QUEUED, (
                "Worker ran before start"
            )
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
        assert store.history(host.calls[0].job) == (
            State.INTERRUPTED,
            State.RECONCILING,
            State.FAILED,
        ), "Illegal state history"
        assert _launch(store, host) is Verdict.DENIED, "Denial not durable"
        assert len(host.calls) == 1, "Retried denied service"


def test_lost_reply_and_collection(host: ManagerFixture) -> None:
    """Never adopt by name, replay dispatch or replace a terminal event."""
    host.seen = _ACTIVE
    with ledger(host.path) as store:
        assert _launch(store, host) is Verdict.ORPHAN, "Adopted by name"
        (attempt,) = host.calls
        assert not claim(store, attempt, "b" * 32, host.seen), (
            "Mismatched invocation accepted"
        )
        assert claim(store, attempt, _ID, host.seen), "Verified worker refused"
        assert not claim(store, attempt, _ID, host.seen), "Duplicate worker claimed"
        assert _launch(store, host) is Verdict.LIVE, "Live worker not recognized"
        event = Stop("success", "0")
        assert not finalize(store, attempt, "b" * 32, event), (
            "Foreign finalizer accepted"
        )
        assert not finalize(store, Attempt(attempt.job, 2), _ID, event), (
            "Stale finalizer accepted"
        )
        assert finalize(store, attempt, _ID, event), "Finalizer rejected"
        assert finalize(store, attempt, _ID, event), "Duplicate event rejected"
        assert not finalize(store, attempt, _ID, Stop(None, None)), (
            "Finalizer overwrote result"
        )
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
        assert not finalize(store, attempt, _ID, Stop("success", "0")), (
            "Replaced missing fields"
        )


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
        db.execute("DROP TABLE execution_modes")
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


def test_preserve_legacy_worker(host: ManagerFixture) -> None:
    """Retain the worker and history through a failed upgrade and retry."""
    from khufu.adapters import ledger_schema
    from tests.ledger_refusal import require_refusal
    from tests.submission_fixture import snapshot

    with ledger(host.path) as store:
        assert _launch(store, host) is Verdict.UNKNOWN, "Missing submission"
        attempt = host.calls[0]
        assert claim(store, attempt, _ID, _ACTIVE), "Failed to bind initial worker"
        worker = store.worker(attempt.job)
        history = store.history(attempt.job)
        assert history, "Empty history"
    with contextlib.closing(sqlite3.connect(host.path / "ledger.db")) as db:
        db.execute("DROP TABLE execution_modes")
        db.execute("PRAGMA user_version=3")
    before = snapshot(host.path)
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(ledger_schema, "MODES", "invalid ddl")
        require_refusal(host.path, "^ledger migration v4 transaction failed$")
    assert snapshot(host.path) == before, "Partial migration"
    with ledger(host.path) as reader:
        assert reader.worker(attempt.job) == worker, "Lost legacy worker"
        assert reader.history(attempt.job) == history, "Changed legacy history"
        assert reader.execution_mode(attempt.job) is None, "Guessed ownership"


def test_foreground_replay(host: ManagerFixture) -> None:
    """Restored manager access cannot transfer a job to a transient unit."""
    with ledger(host.path) as store:
        job = store.new_job_id()
        with store.transaction():
            store.reserve_submission(_REQUEST, job, Mode.FOREGROUND)
        assert _launch(store, host) is Verdict.UNKNOWN, "Invented a service outcome"
        assert not host.calls, "Created an additional execution"
        assert store.worker(job) is None, "Inserted a service for foreground work"
