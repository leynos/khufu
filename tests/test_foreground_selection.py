"""Check session selection and independently observe durable execution modes."""

import contextlib
import dataclasses as dc
import os
import sqlite3
import typing as typ
from unittest import mock

import pytest

from khufu.adapters.commands.supervision import UserServices
from khufu.adapters.ledger import ledger
from khufu.application.submission import submit
from khufu.domain import supervision as svc
from khufu.domain.ledger import Digest, LedgerError
from khufu.domain.submission import Mode, Receipt, Refusal, Session, Status
from tests import submission_fixture
from tests.ledger_refusal import remove_mode_extensions
from tests.submission_fixture import ENV, MANAGER, REQUEST, seed, snapshot

if typ.TYPE_CHECKING:
    from pathlib import Path


@pytest.mark.parametrize(
    ("status", "mode"),
    [
        (Status.REACHABLE, Mode.SUPERVISED),
        (Status.ABSENT, Mode.FOREGROUND),
        (Status.UNSAFE, None),
        (Status.UNKNOWN, None),
    ],
)
def test_selection(status: Status, mode: Mode | None) -> None:
    """Only matching non-root identities may select either mode."""
    session = Session(ENV, MANAGER.uid, status)
    assert session.select(MANAGER, REQUEST) is mode, "Wrong execution policy"
    for mismatch in (
        dc.replace(session, uid=0),
        dc.replace(session, uid=MANAGER.uid + 1),
        dc.replace(session, environment=Digest.of(b"other")),
    ):
        assert mismatch.select(MANAGER, REQUEST) is None, "Unsafe owner"
    other = dc.replace(REQUEST.plan, environment=Digest.of(b"other"))
    assert session.select(MANAGER, dc.replace(REQUEST, plan=other)) is None, (
        "Cross-environment reservation"
    )


@pytest.mark.parametrize(
    ("address", "error", "status"),
    [
        ({"SYSTEMD_BUS_ADDRESS": "other"}, FileNotFoundError, Status.UNSAFE),
        ({"DBUS_SESSION_BUS_ADDRESS": "other"}, FileNotFoundError, Status.UNSAFE),
        ({"XDG_RUNTIME_DIR": "/other"}, FileNotFoundError, Status.UNSAFE),
        ({}, PermissionError, Status.UNKNOWN),
        ({}, None, Status.UNKNOWN),
        ({}, FileNotFoundError, Status.UNKNOWN),
    ],
)
def test_no_session(
    tmp_path: Path,
    address: dict[str, str],
    error: type[OSError] | None,
    status: Status,
) -> None:
    """A missing variable alone cannot establish absence or queue work."""
    with ledger(tmp_path) as store:
        seed(store)
        before = snapshot(tmp_path)
        with (
            mock.patch.dict(os.environ, address, clear=True),
            mock.patch.object(os, "getuid", return_value=MANAGER.uid),
            mock.patch.object(os, "lstat", side_effect=error),
            mock.patch("khufu.adapters.commands.supervision._run", return_value=None),
        ):
            session = UserServices.session(ENV)
            observed = UserServices.probe(ENV)
        assert session.status is status, "Session evidence collapsed"
        selected = Mode.FOREGROUND if status is Status.ABSENT else None
        assert session.select(MANAGER, REQUEST) is selected, "Unsafe selection"
        assert observed == (session if status is Status.ABSENT else None), (
            "Unsafe probe"
        )
        result = submit(store, REQUEST, MANAGER, observed)
        assert result is Refusal.USER_MANAGER_UNAVAILABLE, "Unexpected dispatch"
        assert snapshot(tmp_path) == before, "Foreground execution enabled early"


def test_mode_commit(tmp_path: Path) -> None:
    """A second connection sees all three records together or none of them."""
    with ledger(tmp_path) as store, ledger(tmp_path) as reader:
        seed(store)
        job = store.new_job_id()
        with store.transaction():
            store.reserve_submission(REQUEST, job, Mode.FOREGROUND)
            assert reader.execution_mode(job) is None, "Uncommitted mode"
            assert reader.find_submission(REQUEST) is None, "Uncommitted mapping"
        assert reader.execution_mode(job) is Mode.FOREGROUND, "Missing mode"
        before = snapshot(tmp_path)
        replay = submit(reader, REQUEST, MANAGER, MANAGER)
        assert isinstance(replay, Receipt), "Lost existing receipt"
        assert replay.job.job == job, "Wrong job"
        assert not replay.created, "Duplicate dispatch"
        assert snapshot(tmp_path) == before, "Manager changed mode"


def test_mode_rollback(tmp_path: Path) -> None:
    """Failure on the mode write must roll back job and mapping."""
    with ledger(tmp_path) as store:
        seed(store)
        before = snapshot(tmp_path)
        with (
            pytest.raises(LedgerError, match="transaction failed"),
            store.transaction(),
        ):
            store.reserve_submission(REQUEST, store.new_job_id(), typ.cast("Mode", 9))
        assert snapshot(tmp_path) == before, "Partial reservation"


@pytest.mark.parametrize("with_worker", [False, True])
def test_legacy(tmp_path: Path, *, with_worker: bool) -> None:
    """Preserve pre-existing queued jobs without guessing ownership."""
    from khufu.application.supervision import supervise
    from khufu.domain.supervision import Attempt, Verdict, Worker

    original = submission_fixture.pending_job(tmp_path)
    job = original.job
    with ledger(tmp_path) as store:
        if with_worker:
            with store.transaction():
                store.save_worker(Worker(Attempt(job), "a" * 32))
        assert store.execution_mode(job) is Mode.SUPERVISED, "Missing supervised mode"
    _restore_v6_fixture(tmp_path)
    with ledger(tmp_path) as reopened:
        assert reopened.execution_mode(job) is None, "Inferred legacy ownership"
        assert reopened.find_submission(REQUEST) == (original, REQUEST.plan), (
            "Migration lost queued job"
        )
        host = mock.Mock()
        host.probe.return_value = MANAGER
        before = snapshot(tmp_path)
        assert supervise(reopened, host, REQUEST, MANAGER) is Verdict.UNKNOWN, (
            "Assumed legacy ownership"
        )
        host.start.assert_not_called()
        host.inspect.assert_not_called()
        assert snapshot(tmp_path) == before, "Legacy replay changed evidence"


@pytest.mark.parametrize("mode", list(Mode))
def test_absent_replay(tmp_path: Path, mode: Mode) -> None:
    """Return only exact committed identities after confirmed manager loss."""
    absent = Session(ENV, MANAGER.uid, Status.ABSENT)
    with ledger(tmp_path) as store:
        seed(store)
        assert (
            submit(store, REQUEST, MANAGER, absent) is Refusal.USER_MANAGER_UNAVAILABLE
        ), "Fresh request admitted"
        job = store.new_job_id()
        with store.transaction():
            store.reserve_submission(REQUEST, job, mode)
        before = snapshot(tmp_path)
        result = submit(store, REQUEST, MANAGER, absent)
        assert isinstance(result, Receipt), "Replay lost original identity"
        assert not result.created, "Duplicate dispatch"
        assert result.job.job == job, "Replay returned a different job"
        assert store.execution_mode(job) is mode, "Changed original owner"
        other = dc.replace(REQUEST.plan, plan=Digest.of(b"other"))
        conflict = submit(store, dc.replace(REQUEST, plan=other), MANAGER, absent)
        assert conflict is Refusal.IDEMPOTENCY_CONFLICT, "Lost scoped conflict"
        for unsafe in (
            dc.replace(absent, uid=0),
            dc.replace(absent, status=Status.UNKNOWN),
        ):
            denied = submit(store, REQUEST, MANAGER, unsafe)
            assert denied is Refusal.USER_MANAGER_UNAVAILABLE, "Unverified replay"
        assert snapshot(tmp_path) == before, "Replay changed durable state"


@pytest.mark.parametrize("interrupted", [False, True])
def test_migrated_controls(tmp_path: Path, *, interrupted: bool) -> None:
    """A missing unit cannot authorize cancellation or recovery of an old job."""
    from khufu.application.job_controls import Observers
    from khufu.application.jobs import advance
    from khufu.application.lifecycle import cancel, resume
    from khufu.domain.jobs import State
    from khufu.domain.supervision import Attempt, Worker

    original = submission_fixture.pending_job(tmp_path)
    job = original.job
    with ledger(tmp_path) as store:
        with store.transaction():
            store.save_worker(Worker(Attempt(job), "b" * 32))
        advance(store, job, State.RUNNING)
        if interrupted:
            advance(store, job, State.INTERRUPTED)
    _restore_v6_fixture(tmp_path)
    inspect = mock.Mock(
        return_value=svc.Observation(
            svc.Load.ABSENT, svc.Activity.IDLE, svc.Outcome.SUCCESS, ""
        )
    )
    stop = mock.Mock(return_value=False)
    with ledger(tmp_path) as migrated:
        before = snapshot(tmp_path)
        if interrupted:
            state = resume(
                migrated, original, key=REQUEST.key, observers=Observers(inspect)
            )
            assert state is State.INTERRUPTED, "Guessed service loss"
        else:
            assert cancel(migrated, job, stop, inspect=inspect) is State.RUNNING, (
                "Cancelled legacy job"
            )
        stop.assert_not_called()
        inspect.assert_not_called()
        assert snapshot(tmp_path) == before, "Legacy control mutated the ledger"


@pytest.mark.parametrize("inactive", [True, False])
def test_replay_through_absent_probe(tmp_path: Path, *, inactive: bool) -> None:
    """Route verified absence through the detached adapter without dispatch."""
    from khufu.application.supervision import supervise, supervise_with_receipt
    from khufu.cli.submission import acknowledgement
    from khufu.domain.supervision import Verdict

    original = submission_fixture.pending_job(tmp_path)
    reply = mock.Mock(
        exit_code=0,
        stderr="",
        stdout=(
            f"Id=user@{MANAGER.uid}.service\nLoadState=loaded\n"
            "ActiveState=inactive\nSubState=dead\nMainPID=0\nJob=\nResult=success\n"
            if inactive
            else f"Id=user@{MANAGER.uid}.service\nLoadState=loaded\n"
            "ActiveState=active\nSubState=running\nMainPID=42\nJob=\nResult=success\n"
        ),
    )
    with ledger(tmp_path) as store:
        before = snapshot(tmp_path)
        with (
            mock.patch.dict(os.environ, {}, clear=True),
            mock.patch.object(os, "getuid", return_value=MANAGER.uid),
            mock.patch.object(os, "lstat", side_effect=FileNotFoundError),
            mock.patch("khufu.adapters.commands.supervision._run", return_value=reply),
            mock.patch.object(UserServices, "inspect") as inspect,
            mock.patch.object(UserServices, "start") as start,
        ):
            host = UserServices(tmp_path)
            result = supervise(store, host, REQUEST, MANAGER)
            replay = supervise_with_receipt(store, host, REQUEST, MANAGER)
        inspect.assert_not_called()
        start.assert_not_called()
        assert snapshot(tmp_path) == before, "Second effect recorded"
        if not inactive:
            assert result is Refusal.USER_MANAGER_UNAVAILABLE, "Hidden manager accepted"
            assert replay is result, "Unverified replay"
            return
        assert result is Verdict.UNKNOWN, "Exact replay refused"
        assert not isinstance(replay, Refusal), "Replay refused"
        receipt, observation = replay
        assert observation is Verdict.UNKNOWN, "Invented a service observation"
        assert receipt == Receipt(original, created=False), "Wrong receipt"
        response = acknowledgement(receipt)
        assert response.job_id == "job_" + original.job.value.hex(), "Job lost"
        assert response.status == "accepted", "Incorrect terminal claim"
        assert response.result == {"created": False}, "Replay marked as new"
        assert store.execution_mode(original.job) is Mode.SUPERVISED, "Mode changed"


def _restore_v6_fixture(tmp_path: Path) -> None:
    """Remove the mode and plan tables from a closed, disposable test database."""
    with contextlib.closing(sqlite3.connect(tmp_path / "ledger.db")) as db:
        remove_mode_extensions(db)
        db.execute("PRAGMA user_version=6")


def _assert_prune_refused(tmp_path: Path, job: Digest) -> None:
    """Check policy refusal before the command can query the service."""
    from tests.test_jobs_commands import _call

    (tmp_path / "cluster").write_bytes(b"untouched")
    absent = svc.Observation(
        svc.Load.ABSENT, svc.Activity.IDLE, svc.Outcome.SUCCESS, ""
    )
    env = {"XDG_STATE_HOME": str(tmp_path), "XDG_CONFIG_HOME": str(tmp_path)}
    with (
        mock.patch.dict(os.environ, env, clear=True),
        mock.patch.object(UserServices, "inspect", return_value=absent) as inspect,
    ):
        result = _call(6, "jobs", "prune", "--job", "job_" + job.value.hex())
    inspect.assert_not_called()
    assert result["error"]["code"] == "JOB_RETAINED", "Wrong refusal"
    assert not result["error"]["retryable"], "Legacy ownership cannot be retried"


@pytest.mark.parametrize("public", [True, False])
def test_migrated_prune(tmp_path: Path, *, public: bool) -> None:
    """A missing unit cannot authorize deletion of legacy terminal evidence."""
    from khufu.application.jobs import advance
    from khufu.application.ledger import append
    from khufu.application.lifecycle import prune
    from khufu.domain.jobs import Result, State
    from khufu.domain.ledger import Artefact
    from tests.job_fixture import FIRST, JOB, enqueue_supervised, observed

    path = tmp_path / "khufu"
    with ledger(path) as store:
        enqueue_supervised(store)
        advance(store, JOB, State.RUNNING)
        advance(store, JOB, FIRST)
        advance(store, JOB, observed(Result.SUCCESS))
        event = store.events(JOB)[-1].event
        evidence = Artefact(Digest.of(b"retained"), event)
        append(store, evidence)
        advance(store, JOB, State.SUCCEEDED)
    _restore_v6_fixture(path)
    with ledger(path) as migrated:
        assert migrated.execution_mode(JOB) is None, "Inferred execution owner"
        assert migrated.worker(JOB) is None, "Worker could mask unsafe retention"
    before = snapshot(path)
    if public:
        _assert_prune_refused(tmp_path, JOB)
    else:
        with ledger(path) as store:
            assert not prune(store, JOB), "Removed legacy history"
    with ledger(path) as reopened:
        assert reopened.artefacts(event) == (evidence,), "Lost step evidence"
    assert snapshot(path) == before, "Legacy pruning changed durable state"


def test_foreground_replay(tmp_path: Path) -> None:
    """Restored manager access cannot transfer a job to a transient unit."""
    from khufu.application.supervision import supervise
    from khufu.domain.supervision import Verdict

    with ledger(tmp_path) as store:
        seed(store)
        job = store.new_job_id()
        with store.transaction():
            store.reserve_submission(REQUEST, job, Mode.FOREGROUND)
        host = mock.create_autospec(UserServices, instance=True)
        host.probe.return_value = MANAGER
        assert supervise(store, host, REQUEST, MANAGER) is Verdict.UNKNOWN, (
            "Invented a service outcome"
        )
        host.start.assert_not_called()
        host.inspect.assert_not_called()
        assert store.worker(job) is None, "Inserted a service for foreground work"


@pytest.mark.parametrize(
    ("replacement", "exit_code", "stderr", "override"),
    [
        ("Job=1", 0, "", {}),
        ("Job=\nJob=", 0, "", {}),
        ("", 0, "", {}),
        ("Job=", 1, "", {}),
        ("Job=", 0, "warning", {}),
        ("Job=", 0, "", {"DBUS_SYSTEM_BUS_ADDRESS": "unix:path=/missing"}),
    ],
)
def test_inconclusive_service(
    replacement: str, exit_code: int, stderr: str, override: dict[str, str]
) -> None:
    """Contradictory system evidence must never unlock replay."""
    reply = mock.Mock(
        exit_code=exit_code,
        stderr=stderr,
        stdout=(
            f"Id=user@{MANAGER.uid}.service\nLoadState=loaded\n"
            f"ActiveState=inactive\nSubState=dead\nMainPID=0\n{replacement}\nResult=success\n"
        ),
    )
    with (
        mock.patch.dict(os.environ, override, clear=True),
        mock.patch.object(os, "getuid", return_value=MANAGER.uid),
        mock.patch.object(os, "lstat", side_effect=FileNotFoundError),
        mock.patch(
            "khufu.adapters.commands.supervision._run", return_value=reply
        ) as run,
    ):
        assert UserServices.session(ENV).status is Status.UNKNOWN, "False absence"
        if override:
            run.assert_not_called()
        else:
            run.assert_awaited_once()
