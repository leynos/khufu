"""Reopen local start evidence and interleave competing worker transactions."""

import asyncio
import sqlite3
import sys
import typing as typ
from contextlib import closing
from unittest import mock

import pytest

from khufu.adapters.ledger import ledger, read_ledger
from khufu.application.jobs import advance, recover
from khufu.application.lifecycle import cancel, fail_start, prune
from khufu.application.supervision import _reject_local, supervise
from khufu.domain import ledger as m
from khufu.domain.jobs import State
from khufu.domain.supervision import Attempt, Start, Worker
from tests.ledger_refusal import require_version_rollback
from tests.protocol_child import capture
from tests.service_fixture import ABSENT_SERVICE
from tests.submission_fixture import MANAGER, REQUEST, seed, snapshot
from tests.test_creation_readiness import completed as completed
from tests.test_job_controls import queued as queued

if typ.TYPE_CHECKING:
    from pathlib import Path


@pytest.mark.parametrize("cancel_first", [False, True])
def test_local_start(tmp_path: Path, *, cancel_first: bool) -> None:
    """A cancellation during the launch keeps the reservation unresolved."""
    stop = mock.Mock()

    def reject(attempt: Attempt) -> Start:
        """Return a local failure after the optional competing cancellation.

        Returns
        -------
        Start
            The definite pre-manager failure.
        """
        if cancel_first:
            with ledger(tmp_path) as writer:
                cancel(writer, attempt.job, stop, inspect=lambda _: ABSENT_SERVICE)
        return Start.INVALID

    host = mock.Mock(
        start=mock.Mock(side_effect=reject),
        probe=mock.Mock(return_value=MANAGER),
        inspect=mock.Mock(return_value=ABSENT_SERVICE),
    )
    with ledger(tmp_path) as store:
        seed(store)
        first = supervise(store, host, REQUEST, MANAGER)
    attempt = host.start.call_args.args[0]
    job = attempt.job
    with read_ledger(tmp_path) as reader:
        assert reader.history(job) == (
            () if cancel_first else (State.INTERRUPTED, State.RECONCILING, State.FAILED)
        ), "Local refusal overrode cancellation"
        assert reader.local_refusal(attempt) == (
            None if cancel_first else "LOCAL_ARGUMENT"
        ), "Wrong retained cause"
    with ledger(tmp_path) as writer:
        assert supervise(writer, host, REQUEST, MANAGER) is first, "Changed replay"
        assert writer.cancelling(job) is cancel_first, "Lost cancellation"
        assert not prune(writer, job), "Pruned outstanding reservation"
    host.start.assert_called_once()
    stop.assert_not_called()


def _read_back(directory: Path, attempt: Attempt) -> None:
    """Check receipt in a new interpreter without the original sink."""
    with read_ledger(directory) as reader:
        assert reader.local_refusal(attempt) == "LOCAL_ARGUMENT", "Lost local reason"


@pytest.fixture
def reserved(tmp_path: Path, queued: Attempt) -> Attempt:
    """Seed a real worker reservation with no service identity.

    Returns
    -------
    Attempt
        The exact queued attempt.
    """
    with ledger(tmp_path) as store, store.transaction():
        store.save_worker(Worker(queued))
    return queued


def test_reopen(tmp_path: Path, reserved: Attempt) -> None:
    """A second interpreter recovers the reason without diagnostic output."""
    with ledger(tmp_path) as store:
        _reject_local(store, Worker(reserved))
    script = """
import sys
from pathlib import Path
from khufu.adapters.ledger_schema import restore_digest
from khufu.domain.supervision import Attempt
from tests.test_local_start_storage import _read_back
job = restore_digest(bytes.fromhex(sys.argv[2]))
_read_back(Path(sys.argv[1]), Attempt(job, int(sys.argv[3])))
"""
    child = capture(
        sys.executable,
        "-c",
        script,
        tmp_path,
        reserved.job.value.hex(),
        str(reserved.number),
    )
    status, stdout, stderr = asyncio.run(asyncio.wait_for(child, 30))
    assert status == 0, "Independent reader lost refusal"
    assert (stdout, stderr) == ("", ""), "Unexpected child diagnostics"
    _read_back(tmp_path, reserved)


@pytest.mark.parametrize(
    "change",
    [
        "UPDATE execution_modes SET mode=2",
        "UPDATE controls SET environment=randomblob(32)",
        "DELETE FROM controls",
        "UPDATE controls SET pruned=0",
        "UPDATE controls SET pruned=1",
        "UPDATE workers SET attempt=2",
        "UPDATE workers SET invocation=lower(hex(randomblob(16)))",
        "UPDATE workers SET denied=1",
        "UPDATE workers SET finalized=1",
        "UPDATE workers SET result='success'",
        "UPDATE workers SET status='0'",
        "INSERT INTO workers SELECT job,2,NULL,0,0,NULL,NULL FROM workers",
    ],
)
def test_ineligible(tmp_path: Path, reserved: Attempt, change: str) -> None:
    """Neither an obsolete claim nor a corrupt control can qualify."""
    with closing(sqlite3.connect(tmp_path / "ledger.db")) as db, db:
        db.execute("PRAGMA ignore_check_constraints=ON")
        db.execute(change)
    before = snapshot(tmp_path)
    with ledger(tmp_path) as store, store.transaction():
        assert not store.reserve_local_refusal(reserved), "Ineligible refusal"
    assert snapshot(tmp_path) == before, "Changed stale attempt"


def test_not_queued(tmp_path: Path, reserved: Attempt) -> None:
    """An obsolete local failure cannot append evidence after interruption."""
    with ledger(tmp_path) as store:
        advance(store, reserved.job, State.INTERRUPTED)
        before = snapshot(tmp_path)
        _reject_local(store, Worker(reserved))
        assert snapshot(tmp_path) == before, "Receipt recorded after interruption"


@pytest.mark.parametrize("edge", ["interrupted", "reconciling", "failed", "receipt"])
def test_abort(tmp_path: Path, reserved: Attempt, edge: str) -> None:
    """Abort each insert after SQLite has written it but before commit."""
    with (
        ledger(tmp_path) as store,
        closing(sqlite3.connect(tmp_path / "ledger.db")) as db,
    ):
        if edge == "receipt":
            guard = "local_refusals"
        else:
            guard = f"job_history WHEN NEW.action='{edge}'"
        db.executescript(
            f"CREATE TRIGGER refusal_fault AFTER INSERT ON {guard} "
            "BEGIN SELECT RAISE(ABORT,'write interrupted'); END;"
        )
        before = snapshot(tmp_path)
        with pytest.raises(m.LedgerError):
            _reject_local(store, Worker(reserved))
        assert snapshot(tmp_path) == before, "Partial failed transition"
        db.execute("DROP TRIGGER refusal_fault")
    with read_ledger(tmp_path) as reader:
        assert reader.local_refusal(reserved) is None, "Uncommitted reason"


def test_sealed(tmp_path: Path, reserved: Attempt) -> None:
    """Reject duplicate receipts, late manager writes and direct deletion."""
    job = reserved.job
    with ledger(tmp_path) as store:
        with pytest.raises(m.LedgerError, match="transaction"):
            store.reserve_local_refusal(reserved)
        _reject_local(store, Worker(reserved))
        before = snapshot(tmp_path)
        for replacement in (
            Worker(reserved, "a" * 32),
            Worker(reserved, denied=True),
            Worker(Attempt(job, 2)),
        ):
            with pytest.raises(m.LedgerError, match="retained"), store.transaction():
                store.save_worker(replacement)
        with pytest.raises(m.LedgerError, match="retained"), store.transaction():
            store.discard(job)
        with pytest.raises(m.LedgerError, match="write failed"), store.transaction():
            store.reserve_local_refusal(reserved)
        with pytest.raises(m.LedgerReferenceError):
            store.local_refusal(Attempt(job, 2))
        assert cancel(store, job, mock.Mock()) is State.FAILED, "Changed refused job"
        assert snapshot(tmp_path) == before, "Replaced refusal"


@pytest.mark.parametrize(
    "fault",
    [
        "UPDATE local_refusals SET reason='denied'",
        "UPDATE workers SET denied=1",
        "UPDATE controls SET environment=randomblob(32)",
        "DELETE FROM job_history WHERE action='interrupted'",
        "DROP TABLE local_refusals",
    ],
)
def test_corrupt(tmp_path: Path, reserved: Attempt, fault: str) -> None:
    """Revalidate evidence even after the connection passed schema checks."""
    with ledger(tmp_path) as writer:
        _reject_local(writer, Worker(reserved))
    with read_ledger(tmp_path) as reader:
        with closing(sqlite3.connect(tmp_path / "ledger.db")) as db, db:
            db.execute("PRAGMA ignore_check_constraints=ON")
            db.execute(fault)
        with pytest.raises(m.LedgerError):
            reader.local_refusal(reserved)


def test_upgrade_ten(tmp_path: Path, completed: m.Digest) -> None:
    """Retain creation, readiness and target records over a failed migration."""
    with ledger(tmp_path) as writer, writer.transaction():
        owner = writer.worker(completed)
        assert owner is not None, "Missing creation worker"
        writer.save_target_refusal(owner)
    with closing(sqlite3.connect(tmp_path / "ledger.db")) as db:
        db.executescript("DROP TABLE local_refusals; PRAGMA user_version=10;")
    before = snapshot(tmp_path)
    require_version_rollback(tmp_path, "LOCAL_REFUSALS", 10)
    assert snapshot(tmp_path) == before, "Changed v10 before commit"
    with ledger(tmp_path) as writer:
        assert writer.target_refusal(completed) == owner.attempt, "Lost target refusal"
        assert writer.local_refusal(owner.attempt) is None, "Invented local failure"
    assert set(before) <= set(snapshot(tmp_path)), "Missing v10 rows"


def test_unknown(tmp_path: Path, reserved: Attempt) -> None:
    """A failed historical reservation does not identify a cause."""
    with ledger(tmp_path) as store, store.transaction():
        fail_start(store, Worker(reserved), recover(store, reserved.job))
    with read_ledger(tmp_path) as reader:
        assert reader.local_refusal(reserved) is None, "Inferred reason"


def test_missing_relation(tmp_path: Path, reserved: Attempt) -> None:
    """Losing the receipt relation closes the replacement path."""
    with ledger(tmp_path) as writer:
        with closing(sqlite3.connect(tmp_path / "ledger.db")) as db:
            db.execute("DROP TABLE local_refusals")
        with pytest.raises(m.LedgerError, match="unavailable"), writer.transaction():
            writer.save_worker(Worker(reserved, denied=True))


def test_dispatch_witness(tmp_path: Path, queued: Attempt) -> None:
    """The manager witness must reject every missing authorization boundary."""
    from tests.manager_fixture import ManagerFixture

    host = ManagerFixture(tmp_path)
    other = Attempt(queued.job, 2)
    with pytest.raises(pytest.fail.Exception, match="Wrong manager environment"):
        host.probe(queued.job)
    with pytest.raises(pytest.fail.Exception, match="Uncommitted dispatch"):
        host.start(queued)
    with pytest.raises(pytest.fail.Exception, match="Unexpected inspection"):
        host.inspect(other)
    with ledger(tmp_path) as store:
        with store.transaction():
            store.save_worker(Worker(queued))
        with pytest.raises(pytest.fail.Exception, match="Wrong worker attempt"):
            host.start(other)
        advance(store, queued.job, State.INTERRUPTED)
        with pytest.raises(pytest.fail.Exception, match="Worker ran before start"):
            host.start(queued)
        with store.transaction():
            fail_start(store, Worker(queued), recover(store, queued.job))
        assert store.history(queued.job) == (State.INTERRUPTED,), "Overrode interrupt"


def test_invalid_worker_entry(tmp_path: Path, reserved: Attempt) -> None:
    """Malformed arguments and a lost reservation cannot authorize execution."""
    from khufu import worker
    from tests.test_worker_entry import worker_argv

    before = snapshot(tmp_path)
    with mock.patch.object(sys, "argv", ["worker"]):
        assert worker._process_exit() == 7, "Empty arguments admitted"
    args = worker_argv(tmp_path, reserved, "run")
    with mock.patch.object(sys, "argv", args):
        assert not worker.enter(), "Unrelated local process claimed a worker"
        with (
            mock.patch.object(worker, "enter", return_value=True),
            mock.patch.object(worker.EnvironmentLocks, "hold") as hold,
            mock.patch.dict(worker.os.environ, {"INVOCATION_ID": "a" * 32}),
        ):
            assert worker.main() == 7, "Unverified reservation entered"
            hold.assert_not_called()
    assert snapshot(tmp_path) == before, "Worker entry modified the reservation"


def test_witness_boundaries(tmp_path: Path, reserved: Attempt) -> None:
    """A missing invocation times out and a clean claim emits no refusal."""
    from tests import test_worker_refusals as probe
    from tests.supervision_diagnostics import check_event
    from tests.test_worker_entry import Clock

    clock = Clock(10)
    host = mock.Mock(inspect=mock.Mock(return_value=ABSENT_SERVICE))
    with mock.patch.object(probe, "time", clock), pytest.raises(TimeoutError):
        probe._observe(host, reserved, active=True)
    assert clock.pauses == [0.1], "Did not wait for a verified invocation"
    (tmp_path / "out").touch()
    (tmp_path / "err").touch()
    probe._output(tmp_path, "", "canary")
    sink = mock.Mock()
    sink.emit('{"message":"supervision","fields":{"reason":"LOCAL_ARGUMENT"}}')
    with pytest.raises(AssertionError, match="Unexpected or unbounded"):
        check_event(sink, "LOCAL_ARGUMENT", "start", "invalid")


def test_absent_replay_reason(tmp_path: Path, reserved: Attempt) -> None:
    """Recover the refusal without treating a missing manager as unit evidence."""
    from khufu.application.supervision import Supervision
    from khufu.domain.submission import Receipt, Session, Status
    from khufu.domain.supervision import Verdict
    from tests.submission_fixture import ENV
    from tests.supervision_diagnostics import check_event

    sink = mock.Mock()
    absent = Session(ENV, MANAGER.uid, Status.ABSENT)
    host = mock.Mock(probe=mock.Mock(return_value=absent))
    with ledger(tmp_path) as store:
        _reject_local(store, Worker(reserved))
        job = store.lookup(m.Job, reserved.job)
        assert job is not None, "Missing admitted job"
        before = snapshot(tmp_path)
        result = Supervision(sink).supervise_with_receipt(store, host, REQUEST, MANAGER)
    assert result == (Receipt(job, created=False), Verdict.UNKNOWN), "Wrong replay"
    host.start.assert_not_called()
    host.inspect.assert_not_called()
    assert snapshot(tmp_path) == before, "Absent replay wrote evidence"
    check_event(sink, "LOCAL_ARGUMENT", "start", "invalid")


@pytest.mark.parametrize("recorded", [False, True])
def test_conflicting_event(
    tmp_path: Path, reserved: Attempt, *, recorded: bool
) -> None:
    """An event for this reservation contradicts local refusal on either path."""
    if recorded:
        with ledger(tmp_path) as writer:
            _reject_local(writer, Worker(reserved))
    with closing(sqlite3.connect(tmp_path / "ledger.db")) as db, db:
        db.execute(
            "INSERT INTO worker_events VALUES(?,?,?)",
            (reserved.job.value, reserved.number, "a" * 32),
        )
    before = snapshot(tmp_path)
    if recorded:
        with read_ledger(tmp_path) as reader, pytest.raises(m.LedgerReferenceError):
            reader.local_refusal(reserved)
    else:
        with ledger(tmp_path) as store:
            _reject_local(store, Worker(reserved))
    assert snapshot(tmp_path) == before, "Conflicting event allowed a refusal"
