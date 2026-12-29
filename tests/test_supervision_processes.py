"""Check the real witness protocol with a controlled user-manager boundary."""

import asyncio
import os
import signal
import sys
import typing as typ
from concurrent import futures
from unittest import mock

import pytest

from khufu import worker
from khufu.adapters.commands import supervision as adapter
from khufu.adapters.ledger import ledger
from khufu.application.jobs import advance, recover
from khufu.application.ledger import append
from khufu.application.supervision import claim, finalize
from khufu.domain import ledger as m
from khufu.domain.jobs import State
from khufu.domain.submission import Manager
from khufu.domain.supervision import Accepted, Attempt, Observation, Stop, Worker
from tests import test_supervision_barrier as hold
from tests import test_supervision_wheel as witness

if typ.TYPE_CHECKING:
    from pathlib import Path

    import cuprum

_ID = "c" * 32
_LIVE = Observation("loaded", "active", "success", _ID)
_GONE = Observation("not-found", "inactive", "success", "")


def _service(path: Path, attempt: Attempt, termination: Stop) -> None:
    """Use a separate connection for the entire controlled service lifetime."""
    with ledger(path) as store:
        witness._wait(lambda: getattr(store.worker(attempt.job), "invocation", None))
        assert claim(store, attempt, _ID, _LIVE), "Uncommitted service start"
        (path / "ready").touch(exist_ok=False)
        witness._wait((path / "release").exists)
        assert finalize(store, attempt, _ID, termination), "Missing stop"


@pytest.mark.parametrize(
    "termination", [Stop("success", "0", _ID), Stop("exit-code", "7", _ID)]
)
def test_observer_disconnect(tmp_path: Path, termination: Stop) -> None:
    """Kill a real child observer and require an independent committed result."""
    host = adapter.UserServices(tmp_path)
    owner = Manager(m.Digest(b"episodic"), 1001)
    running: list[futures.Future[None]] = []
    pending = Observation("loaded", "inactive", "success", "")
    replacement = Observation("loaded", "active", "success", "9" * 32)
    reports: list[Observation] = []

    def launch(attempt: Attempt) -> Accepted:
        """Submit one task to a bounded executor.

        Returns
        -------
        Accepted
            Independent dispatch receipt.
        """
        running.append(pool.submit(_service, tmp_path, attempt, termination))
        return Accepted(_ID)

    def inspect(attempt: Attempt) -> Observation:
        """Supply the identity before collection.

        Returns
        -------
        Observation
            The selected unit or its absence after completion.
        """
        assert attempt.number == 1, "Unexpected retry"
        current = _GONE if running[0].done() else _LIVE
        return reports.pop(0) if reports else current

    def properties(command: cuprum.SafeCmd, seconds: int) -> object:
        """Provide independently checked manager-side properties.

        Returns
        -------
        object
            A successful property response for exactly the requested unit.
        """
        if "--collect" in command.argv:
            assert command.argv[-3:] == ("--", "/usr/bin/sleep", "3"), "Unsafe fixture"
            assert seconds == adapter.START_SECONDS, "Unbounded fixture launch"
            reports.extend([pending] * 2 + [replacement] * 3 + [_GONE])
            return mock.Mock(exit_code=0)
        _, action, unit, fields = command.argv
        assert action == "show", "Unexpected manager action"
        if unit.endswith(".timer"):
            assert fields == "--property=LoadState", "Unexpected timer query"
            return mock.Mock(exit_code=0, stdout="LoadState=not-found")
        assert fields == "--property=Type,ControlGroup,CollectMode", "Missing property"
        assert seconds == adapter.INSPECT_SECONDS, "Unbounded read"
        return mock.Mock(
            exit_code=0,
            stdout=f"Type=exec\nControlGroup=/app/{unit}\nCollectMode=inactive-or-failed",
        )

    with (
        futures.ThreadPoolExecutor(max_workers=1) as pool,
        mock.patch.object(adapter.UserServices, "probe", return_value=owner),
        mock.patch.object(adapter.UserServices, "start", side_effect=launch) as start,
        mock.patch.object(adapter.UserServices, "inspect", side_effect=inspect),
        mock.patch.object(adapter, "_run", side_effect=properties),
    ):
        if termination.result == "success":
            witness._exercise(host, owner.uid)
        else:
            with pytest.raises(AssertionError, match="Wrong stop result"):
                witness._exercise(host, owner.uid)
        start.assert_called_once()
        running[0].result(timeout=2)
    assert (tmp_path / "observing").is_file(), "Observer did not read the ledger"


@pytest.fixture
def reserved(tmp_path: Path) -> Attempt:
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
            store.save_worker(Worker(attempt, _ID))
    return attempt


def _invoke(path: Path, attempt: Attempt, action: str) -> list[str]:
    """Construct only the worker positional values.

    Returns
    -------
    list[str]
        Controlled worker process arguments.
    """
    return ["worker", action, str(path), attempt.job.value.hex(), str(attempt.number)]


def test_cgroup_and_finalizer(tmp_path: Path, reserved: Attempt) -> None:
    """Reject the wrong cgroup, then verify the real worker and stop entry."""
    run = _invoke(tmp_path, reserved, "run")
    post = _invoke(tmp_path, reserved, "finalize")
    with (
        mock.patch.object(sys, "argv", run),
        mock.patch.dict(os.environ, {"INVOCATION_ID": _ID}, clear=True),
        mock.patch.object(
            adapter.UserServices, "inspect", return_value=_LIVE
        ) as inspect,
    ):
        assert not worker.enter(), "Claimed from the observer cgroup"
        inspect.assert_not_called()
        cgroup = tmp_path / "cgroup"
        cgroup.write_text(f"0::/app/{reserved.unit}\n", encoding="utf-8")
        with mock.patch.object(worker, "Path", side_effect=[tmp_path, cgroup] * 2):
            (tmp_path / "release").touch()
            hold.barrier()
            assert (tmp_path / "ready").is_file(), "Worker skipped the claim"
            with mock.patch.object(sys, "argv", post):
                os.environ.update(SERVICE_RESULT="exit-code", EXIT_STATUS="7")
                assert worker.enter(), "Finalizer rejected"
    with ledger(tmp_path) as reader:
        row = reader.worker(reserved.job)
        assert row, "Lost worker"
        assert row.stop, "Missing stop"
        assert row.stop.event, "Missing finalizer event"
        expected = Worker(reserved, _ID, Stop("exit-code", "7", row.stop.event))
        assert reader.worker(reserved.job) == expected, "Stop lost"


def test_protected_worker_storage(tmp_path: Path, reserved: Attempt) -> None:
    """A late claim cannot revive an interrupted job or replace an invocation."""
    with ledger(tmp_path) as store:
        with pytest.raises(m.LedgerError, match="worker transaction required"):
            store.save_worker(Worker(reserved))
        assert not claim(store, reserved, _ID, None), "Missing properties accepted"
        advance(store, reserved.job, State.INTERRUPTED)
        assert not claim(store, reserved, _ID, _LIVE), "Interrupted job revived"
        assert recover(store, reserved.job).state is State.INTERRUPTED, "State changed"


def test_witness_deadlines(tmp_path: Path) -> None:
    """The harness cannot certify an absent signal or undelegated host."""
    controllers = tmp_path / "cgroup.controllers"
    controllers.write_text("pids", encoding="utf-8")
    with pytest.raises(AssertionError, match="Missing user delegation"):
        witness._delegation(tmp_path)
    controllers.write_text("pids memory", encoding="utf-8")
    witness._delegation(tmp_path)
    with (
        mock.patch.object(witness.time, "monotonic", side_effect=[0, 11]),
        pytest.raises(TimeoutError, match="observation deadline"),
    ):
        witness._wait(lambda: False)


def _run_witness(*args: str) -> None:
    """Pass the same explicit process arguments to both witness modes."""
    with mock.patch.object(sys, "argv", ["witness", *args]):
        witness.main()


def test_observer_requires_committed_running_state(
    tmp_path: Path, reserved: Attempt
) -> None:
    """The observer may signal readiness only for a running job."""
    with pytest.raises(AssertionError, match="Observer missed running worker"):
        _run_witness("observe", str(tmp_path), reserved.job.value.hex())
    assert not (tmp_path / "observing").exists(), "Ready while queued"
    with ledger(tmp_path) as store:
        assert claim(store, reserved, _ID, _LIVE), "Worker failed to claim"
    with mock.patch.object(witness.time, "sleep") as pause:
        _run_witness("observe", str(tmp_path), reserved.job.value.hex())
        pause.assert_called_once_with(20)
    assert (tmp_path / "observing").exists(), "Missed readiness"


def test_finalized_invocation_is_immutable(tmp_path: Path, reserved: Attempt) -> None:
    """Bypassing the application guard cannot overwrite the durable stop."""
    event = Stop("exit-code", "4", "d" * 32)
    with ledger(tmp_path) as store:
        assert claim(store, reserved, _ID, _LIVE), "Service refused"
        assert finalize(store, reserved, _ID, event), "Stop refused"
        with (
            pytest.raises(m.LedgerError, match="conflicting worker record"),
            store.transaction(),
        ):
            store.save_worker(Worker(reserved, _ID, Stop("success", "0", "c" * 32)))
        expected = Worker(reserved, _ID, event)
        assert store.worker(reserved.job) == expected, "Conflicting stop leaked"


def test_hold_timeout(tmp_path: Path) -> None:
    """Never infer release from elapsed time."""
    with (
        mock.patch.object(hold.time, "monotonic", side_effect=[0, 1, 32]),
        mock.patch.object(hold.time, "sleep") as sleep,
        pytest.raises(TimeoutError, match="worker hold expired"),
    ):
        hold.wait_for_release(tmp_path)
    sleep.assert_called_once_with(0.05)


def test_checkout_is_not_installation(tmp_path: Path) -> None:
    """Refuse a checkout before probing or contacting a user manager."""
    with (
        mock.patch.object(witness.khufu, "__file__", str(tmp_path / "checkout")),
        mock.patch.object(adapter.UserServices, "probe") as probe,
        pytest.raises(AssertionError, match="Checkout import"),
    ):
        _run_witness(str(tmp_path))
    probe.assert_not_called()
    assert not list(tmp_path.iterdir()), "Private witness leaked"


def test_unusable_manager() -> None:
    """Remote bus overrides, transport failure and a stopping manager all fail."""
    session = {"XDG_RUNTIME_DIR": f"/run/user/{os.getuid()}"}
    env = m.Digest(b"ghillie")
    host = adapter.UserServices
    stopping = mock.Mock(exit_code=1, stdout="stopping")
    with (
        mock.patch.object(
            adapter, "_run", side_effect=[None, stopping, stopping]
        ) as run,
        mock.patch.dict(os.environ, session, clear=True),
    ):
        with mock.patch.dict(os.environ, SYSTEMD_BUS_ADDRESS="unix:path=/missing"):
            assert host.probe(env) is None, "Remote bus override accepted"
            run.assert_not_called()
        assert host.probe(env) is None, "Absent transport accepted"
        assert host.probe(env) is None, "Stopping manager accepted"
        assert host.inspect(Attempt(env)) is None, "Failed unit read accepted"


def test_witness_directory_lifetime(tmp_path: Path) -> None:
    """Validate private storage location and cleanup on a completed fixture run."""
    with mock.patch.object(witness, "witness") as exercise:
        _run_witness(str(tmp_path))
    exercise.assert_called_once()
    (directory,) = exercise.call_args.args
    assert directory.parent == tmp_path, "Wrong parent"
    assert not directory.exists(), "Leaked temporary state"


def test_receipt_deadline(tmp_path: Path, reserved: Attempt) -> None:
    """An exec-first worker exits safely if its launcher never commits."""
    import time

    group = tmp_path / "cgroup"
    group.write_text(f"0::/app/{reserved.unit}\n", encoding="utf-8")
    with (
        mock.patch.object(sys, "argv", _invoke(tmp_path, reserved, "run")),
        mock.patch.object(worker, "Path", side_effect=[tmp_path, group]),
        mock.patch.object(worker, "time", wraps=time) as clock,
        mock.patch.object(clock, "monotonic", side_effect=[0, 1, 16]),
        mock.patch.object(
            adapter.UserServices,
            "inspect",
            side_effect=AssertionError("Queried manager without receipt"),
        ),
        mock.patch("khufu.worker.ledger") as access,
    ):
        store = access.return_value.__enter__.return_value
        store.worker.return_value = Worker(reserved)
        assert worker.enter() is False, "Ran without a receipt"
        assert clock.sleep.call_args_list == [mock.call(0.05)], "Wrong retry budget"


@pytest.mark.parametrize("controllers", ["memory", "pids", "memory pids"])
def test_witness_requires_delegation_before_probe(
    tmp_path: Path, controllers: str
) -> None:
    """Reject missing controllers before consulting the user manager."""
    witness_delegation = witness._delegation
    group = tmp_path / "manager"
    group.mkdir()
    (group / "cgroup.controllers").write_text(controllers, encoding="utf-8")
    uid = os.getuid()
    with (
        mock.patch.object(
            witness.khufu,
            "__file__",
            str(witness.Path(sys.prefix) / "khufu/__init__.py"),
        ),
        mock.patch.object(
            witness, "_delegation", side_effect=lambda _: witness_delegation(group)
        ) as check,
        mock.patch.object(adapter.UserServices, "probe", return_value=None) as probe,
        mock.patch.object(adapter.UserServices, "start") as launch,
    ):
        if controllers == "memory pids":
            with pytest.raises(AssertionError, match="No usable manager"):
                witness.witness(tmp_path)
            probe.assert_called_once_with(m.Digest(b"episodic"))
        else:
            with pytest.raises(AssertionError, match="Missing user delegation"):
                witness.witness(tmp_path)
            probe.assert_not_called()
        check.assert_called_once_with(
            witness.Path(
                f"/sys/fs/cgroup/user.slice/user-{uid}.slice/user@{uid}.service"
            )
        )
        launch.assert_not_called()


@pytest.mark.parametrize("running", [False, True])
def test_observer_script_lifetime(
    tmp_path: Path, reserved: Attempt, *, running: bool
) -> None:
    """Refuse queued work and reap a live observer on its independent timeout."""
    if running:
        with ledger(tmp_path) as store:
            assert claim(store, reserved, _ID, _LIVE), "Could not start worker"

    async def observe() -> None:
        """Check status and channels before returning to the synchronous test."""
        child = await asyncio.create_subprocess_exec(
            sys.executable,
            witness.__file__,
            "observe",
            str(tmp_path),
            reserved.job.value.hex(),
            stdin=asyncio.subprocess.DEVNULL,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        try:
            if running:
                with pytest.raises(TimeoutError):
                    await asyncio.wait_for(child.communicate(), timeout=5)
            else:
                out, err = await asyncio.wait_for(child.communicate(), timeout=5)
                assert child.returncode == 1, "Queued observer did not reject promptly"
                assert not out, "Observer emitted a success response"
                rejection = b"AssertionError: Observer missed running worker"
                assert err.rstrip().endswith(rejection), "Wrong running-state error"
        finally:
            if child.returncode is None:
                child.kill()
                await child.wait()
        if running:
            assert child.returncode == -signal.SIGKILL, "Timed-out child was not reaped"

    asyncio.run(observe())
    ready = (tmp_path / "observing").exists()
    assert ready is running, "Observer readiness did not match committed state"
