"""Exercise the worker process edge and independent observation contracts."""

import contextlib
import os
import secrets
import sqlite3
import sys
import typing as typ
from unittest import mock

import pytest

from khufu import worker
from khufu.adapters.commands import service_argv
from khufu.adapters.commands import supervision as adapter
from khufu.adapters.ledger import ledger
from khufu.application.jobs import recover
from khufu.application.ledger import append
from khufu.domain import ledger as m
from khufu.domain.jobs import State
from khufu.domain.supervision import Attempt, Verdict, Worker
from tests.supervision_diagnostics import check_event

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from pathlib import Path

_ID = "c" * 32
_PROPERTIES = (
    "LoadState=loaded\nActiveState=active\nResult=success\nInvocationID=" + _ID
)


class Clock:
    """Advance the synthetic clock once per requested sleep."""

    def __init__(self, step: float) -> None:
        """Begin at zero with no sleep requests."""
        self.step = step
        self.pauses: list[float] = []

    def monotonic(self) -> float:
        """Read virtual elapsed time.

        Returns
        -------
        float
            Seconds since the test began.
        """
        return self.step * len(self.pauses)

    def sleep(self, seconds: float) -> None:
        """Record a pause and advance the clock."""
        assert seconds > 0, "Busy poll requested"
        self.pauses.append(seconds)


def reserve(tmp_path: Path, identity: str | None) -> Attempt:
    """Seed an unclaimed service using real ledger records.

    Returns
    -------
    Attempt
        The sole authorized job in this fixture.
    """
    env, plan, job = (m.Digest(name) for name in (b"env", b"plan", b"job"))
    attempt = Attempt(job)
    with ledger(tmp_path) as store:
        append(store, m.Environment(env), m.Plan(plan, env), m.Job(job, plan, env))
        with store.transaction():
            store.save_worker(Worker(attempt, identity))
    return attempt


def test_receipt_deadline(tmp_path: Path) -> None:
    """An exec-first worker exits safely if its launcher never commits."""
    attempt = reserve(tmp_path, None)
    host = mock.create_autospec(adapter.UserServices, instance=True)
    clock = Clock(adapter.START_SECONDS + 1)
    with ledger(tmp_path) as store, mock.patch.object(worker, "time", clock):
        claimed = worker.run_claim(store, host, attempt, _ID)
        assert not claimed, "Claimed without a receipt"
        assert not store.history(attempt.job), "Receipt timeout changed the job"
    host.inspect.assert_not_called()
    assert clock.pauses == [0.05], "Wrong receipt deadline"


def test_read_only_inspection(tmp_path: Path) -> None:
    """Classification, history recovery and inspection must never write."""
    attempt = reserve(tmp_path, _ID)
    host = adapter.UserServices(tmp_path)
    reply = mock.Mock(exit_code=0, stdout=_PROPERTIES)
    with (
        ledger(tmp_path) as store,
        mock.patch.object(store, "save_worker") as save,
        mock.patch.object(store, "record") as record,
        mock.patch.object(store, "insert") as insert,
        mock.patch.object(adapter, "_run", return_value=reply) as query,
    ):
        owner = store.worker(attempt.job)
        assert owner, "Lost durable owner"
        seen = host.inspect(attempt)
        query.assert_awaited_once()
        assert owner.classify(seen) is Verdict.LIVE, "Manager response not inspected"
        assert recover(store, attempt.job).state is State.QUEUED, "Unexpected claim"
        save.assert_not_called()
        record.assert_not_called()
        insert.assert_not_called()


def test_claim_writer_boundary(tmp_path: Path) -> None:
    """A second writer can reserve the ledger while manager I/O runs."""
    attempt = reserve(tmp_path, _ID)
    host = adapter.UserServices(tmp_path)

    def probe(*_args: object) -> mock.Mock:
        """Observe the writer lock from an independent connection.

        Returns
        -------
        mock.Mock
            A controlled manager response after the lock probe.
        """
        connection = sqlite3.connect(tmp_path / "ledger.db", timeout=0)
        with contextlib.closing(connection):
            connection.execute("BEGIN IMMEDIATE")
            connection.rollback()
        return mock.Mock(exit_code=0, stdout=_PROPERTIES)

    with (
        ledger(tmp_path) as store,
        mock.patch.object(adapter, "_run", side_effect=probe),
    ):
        assert worker.run_claim(store, host, attempt, _ID), "Did not persist claim"
        assert store.history(attempt.job) == (State.RUNNING,), "Missing claim"


def worker_argv(path: Path, attempt: Attempt, action: str) -> list[str]:
    """Build the positional arguments shared by worker entry tests.

    Returns
    -------
    list[str]
        The action, directory, full job identity and attempt after argv zero.
    """
    return ["worker", action, str(path), attempt.job.value.hex(), str(attempt.number)]


@contextlib.contextmanager
def worker_process(argv: list[str], identity: str) -> cabc.Generator[mock.Mock]:
    """Supply only an invocation identity and the selected command.

    Yields
    ------
    mock.Mock
        The cgroup reader, initially reporting an unrelated service.
    """
    with (
        mock.patch.object(sys, "argv", argv),
        mock.patch.dict(os.environ, {"INVOCATION_ID": identity}, clear=True),
        mock.patch.object(worker, "_cgroup", return_value="0::/unrelated") as group,
    ):
        yield group


def assert_worker_exit(expected: int) -> None:
    """Compare the actual entry result with the required process status."""
    actual = worker.main()
    assert actual == expected, f"Worker exited {actual}, expected {expected}"


@pytest.mark.parametrize("action", ["run", "finalize", "invalid"])
def test_worker_exit(tmp_path: Path, action: str) -> None:
    """A refused claim, finalizer or unknown operation exits with failure."""
    attempt = reserve(tmp_path, _ID)
    argv = worker_argv(tmp_path, attempt, action)
    with worker_process(argv, _ID):
        assert_worker_exit(7)


def test_claim_is_not_completion(tmp_path: Path) -> None:
    """A committed claim alone cannot advertise a successful operation."""
    attempt = reserve(tmp_path, _ID)
    argv = worker_argv(tmp_path, attempt, "run")
    reply = mock.Mock(exit_code=0, stdout=_PROPERTIES)
    with (
        worker_process(argv, _ID) as group,
        mock.patch.object(adapter, "_run", return_value=reply),
    ):
        group.return_value = f"0::/app/{service_argv.unit_name(attempt)}"
        assert_worker_exit(7)
    with ledger(tmp_path) as store:
        assert store.history(attempt.job) == (State.RUNNING,), "Claim not reached"
        environment = {"SERVICE_RESULT": "success", "EXIT_STATUS": "0"}
        with mock.patch.object(worker, "_event_id", return_value="b" * 32):
            assert worker.record_stop(store, attempt, _ID, environment), "Stop refused"
            assert worker.record_stop(store, attempt, _ID, environment), "Replay lost"
        with mock.patch.object(worker, "_event_id", return_value="e" * 32):
            assert not worker.record_stop(store, attempt, _ID, environment), (
                "New event accepted as a replay"
            )


@pytest.mark.parametrize("identity", ["0" * 32, "F" * 32, "c" * 31, ""])
@pytest.mark.parametrize("action", ["run", "finalize"])
def test_invalid_environment_identity(
    tmp_path: Path, identity: str, action: str
) -> None:
    """A malformed environment must never reach authenticated operations."""
    attempt = reserve(tmp_path, _ID)
    with (
        worker_process(worker_argv(tmp_path, attempt, action), identity) as group,
        mock.patch.object(worker, "ledger") as access,
    ):
        group.return_value = f"0::/app/{service_argv.unit_name(attempt)}"
        assert_worker_exit(7)
        access.assert_not_called()


@pytest.mark.parametrize(
    ("action", "reason"),
    [
        ("run", "CGROUP_MISMATCH"),
        ("run", "INVALID_IDENTITY"),
        ("run", "RECEIPT_DEADLINE"),
        ("run", "CLAIM_REFUSED"),
        ("finalize", "IDENTITY_MISMATCH"),
        ("finalize", "FINALIZER_STALE"),
        ("finalize", "FINALIZER_REJECTED"),
    ],
)
def test_private_worker_refusal(tmp_path: Path, action: str, reason: str) -> None:
    """Distinguish exit-7 causes without exposing process data to the handler."""
    canary = secrets.token_hex(16)
    attempt = reserve(tmp_path, None if reason == "RECEIPT_DEADLINE" else _ID)
    if reason == "FINALIZER_STALE":
        attempt = Attempt(attempt.job, 2)
    argv = worker_argv(tmp_path, attempt, action)
    identity = {"INVALID_IDENTITY": "/" + canary, "IDENTITY_MISMATCH": canary}
    sink = mock.Mock()
    with (
        worker_process(argv, identity.get(reason, _ID)) as group,
        mock.patch.object(worker, "time", Clock(adapter.START_SECONDS + 1)),
        mock.patch.object(adapter.UserServices, "inspect", return_value=None),
    ):
        os.environ["SERVICE_RESULT"] = canary
        if reason != "CGROUP_MISMATCH":
            group.return_value = f"0::/{canary}/{service_argv.unit_name(attempt)}"
        if reason == "FINALIZER_REJECTED":
            assert_worker_exit(0)
        assert worker.main(sink=sink) == 7, "Refusal exit changed"
    assert canary not in sink.emit.call_args.args[0], "Private data reached sink"
    if action == "run":
        check_event(sink, reason, "worker", "refused")
    else:
        check_event(sink, reason, "finalize", "rejected")


def test_private_finalizer_failure(tmp_path: Path) -> None:
    """A broken private handler cannot change process status or retain a sink."""
    attempt = reserve(tmp_path, _ID)
    stale = Attempt(attempt.job, 2)
    sink = mock.Mock(emit=mock.Mock(side_effect=OSError("private failure")))
    with (
        worker_process(worker_argv(tmp_path, stale, "finalize"), _ID) as group,
        mock.patch.object(worker, "Diagnostics", return_value=sink),
    ):
        group.return_value = f"0::/app/{service_argv.unit_name(stale)}"
        status = worker._process_exit()
    assert status == 7, "Handler changed finalizer status"
    check_event(sink, "FINALIZER_STALE", "finalize", "rejected")
    sink.close.assert_called_once_with()


def test_run_does_not_open_sink(tmp_path: Path) -> None:
    """The ordinary worker process has no private finalizer stream."""
    attempt = reserve(tmp_path, _ID)
    with (
        worker_process(worker_argv(tmp_path, attempt, "run"), _ID),
        mock.patch.object(worker, "Diagnostics") as diagnostics,
    ):
        assert worker._process_exit() == 7, "Refusal exit changed"
    diagnostics.assert_not_called()
