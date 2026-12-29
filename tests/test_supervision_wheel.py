"""Run only with the installed wheel and finite verification task."""

import asyncio
import json
import os
import secrets
import signal
import sys
import tempfile
import time
import typing as typ
from pathlib import Path
from unittest import mock

import khufu
from khufu.adapters.commands import _systemctl, service_argv
from khufu.adapters.commands import supervision as adapter
from khufu.adapters.commands.service_argv import unit_name
from khufu.adapters.ledger import ledger
from khufu.adapters.ledger_schema import restore_digest
from khufu.application.jobs import recover
from khufu.application.ledger import append
from khufu.application.supervision import finalize, supervise
from khufu.domain.jobs import State
from khufu.domain.ledger import Digest, Environment, Idempotency, Plan
from khufu.domain.submission import Manager, Request
from khufu.domain.supervision import Attempt, Stop, Verdict, Worker

if typ.TYPE_CHECKING:
    import collections.abc as cabc


def _wait(condition: cabc.Callable[[], object]) -> None:
    """Wait for explicit evidence within the independent observer budget.

    Raises
    ------
    TimeoutError
        If the expected state never arrives.
    """
    until = time.monotonic() + 10
    while time.monotonic() < until:
        if condition():
            return
        time.sleep(0.1)
    message = "observation deadline"
    raise TimeoutError(message)


def _observe(directory: Path, attempt: Attempt) -> None:
    """Read from a fresh process before signalling readiness."""
    with ledger(directory) as store:
        assert recover(store, attempt.job).state is State.RUNNING, (
            "Observer missed running worker"
        )
        (directory / "observing").touch(exist_ok=False)
        time.sleep(20)


def _properties(attempt: Attempt) -> None:
    """Prove manager-side service type and cgroup before the observer exits."""
    query = _systemctl(
        "--user", "show", unit_name(attempt), "--property=Type,ControlGroup,CollectMode"
    )
    reply = asyncio.run(adapter._run(query, 5))
    assert reply, "No property response"
    assert reply.exit_code == 0, "Property request failed"
    values = (reply.stdout or "").splitlines()
    assert "Type=exec" in values, "Unexpected service type"
    assert "CollectMode=inactive-or-failed" in values, "Collection disabled"
    group = next(line for line in values if line.startswith("ControlGroup="))
    assert group.endswith("/" + unit_name(attempt)), "Wrong service cgroup"


async def _disconnect(directory: Path, attempt: Attempt) -> int:
    """Terminate the child only after it has independently read the ledger.

    Returns
    -------
    int
        Verified observer termination status.
    """
    isolated = ("-I",) if sys.flags.isolated else ()
    observer = await asyncio.create_subprocess_exec(
        sys.executable,
        *isolated,
        __file__,
        "observe",
        str(directory),
        attempt.job.value.hex(),
    )
    try:
        await asyncio.to_thread(_wait, (directory / "observing").exists)
    finally:
        if observer.returncode is None:
            observer.terminate()
        async with asyncio.timeout(3):
            status = await observer.wait()
    assert status == -signal.SIGTERM, "Observer not terminated"
    return status


def _identity_controls(host: adapter.UserServices, attempt: Attempt) -> None:
    """Challenge the held invocation with missing and conflicting receipts."""
    seen = host.inspect(attempt)
    assert seen, "Held unit unavailable"
    stale = "a" * 32 if seen.invocation != "a" * 32 else "b" * 32
    with ledger(host.directory) as store:
        current = store.worker(attempt.job)
        assert current, "Missing receipt"
        assert current.classify(seen) is Verdict.LIVE, "Lost service"
        for identity in (None, stale):
            candidate = Worker(attempt, identity)
            assert candidate.classify(seen) is Verdict.ORPHAN, "Adopted held unit"
            stop = Stop("success", "0", "c" * 32)
            assert not finalize(store, attempt, identity or "", stop), "Stale event"
        assert store.worker(attempt.job) == current, "Receipt changed"
        assert recover(store, attempt.job).state is State.RUNNING, "Stale stop"
    print("missing and foreign receipts rejected")


def _detach(host: adapter.UserServices, attempt: Attempt) -> None:
    """Terminate only this process's child while the service remains held."""
    _properties(attempt)
    directory = host.directory
    status = asyncio.run(_disconnect(directory, attempt))
    with ledger(directory) as store:
        worker = store.worker(attempt.job)
        assert worker, "Missing attempt after termination"
        state = worker.classify(host.inspect(attempt))
        assert state is Verdict.LIVE, "Worker lost on disconnect"
        print(unit_name(attempt), worker.invocation, status, "active")


def witness(directory: Path) -> None:
    """Exercise one real worker, for example witness(private_path)."""
    assert khufu.__file__, "Missing package path"
    assert Path(khufu.__file__).is_relative_to(sys.prefix), "Checkout import"
    uid = os.getuid()
    group = Path(f"/sys/fs/cgroup/user.slice/user-{uid}.slice/user@{uid}.service")
    _delegation(group)
    host = adapter.UserServices(directory)
    worker = _exercise(host, uid)
    _stale_finalizer(host, worker)


def _delegation(group: Path) -> None:
    """Fail closed before submission if the required controllers are absent."""
    assert {"memory", "pids"} <= set(
        (group / "cgroup.controllers").read_text(encoding="utf-8").split()
    ), "Missing user delegation"


def _exercise(host: adapter.UserServices, uid: int) -> Worker:
    """Run the same independent observer sequence against a selected host.

    Returns
    -------
    Worker
        The collected worker retained for the installed finalizer control.
    """
    directory = host.directory
    env = Digest(b"episodic")
    owner = Manager(env, uid)
    assert host.probe(env) == owner, "No usable manager"
    req = Request(Plan(Digest(b"plan"), env), ("run", "create"), Digest(b"key"))
    with (
        mock.patch.object(service_argv, "_ENTRY", "test_supervision_barrier"),
        ledger(directory) as store,
    ):
        append(store, Environment(env), req.plan)
        result = supervise(store, host, req, owner)
        key = store.lookup(Idempotency, env, req.scope, req.key)
        assert key, "No committed receipt"
        attempt = Attempt(key.job)
        print(
            sys.executable,
            unit_name(attempt),
            repr(result),
            host.inspect(attempt),
            flush=True,
        )
        try:
            _wait((directory / "ready").exists)
            held = supervise(store, host, req, owner)
            assert held is Verdict.LIVE, "Barrier released too early"
            _identity_controls(host, attempt)
            _detach(host, attempt)
        finally:
            (directory / "release").touch()
        _wait(lambda: getattr(store.worker(key.job), "stop", None))
    with ledger(directory) as reader:
        worker = reader.worker(attempt.job)
        assert worker, "Missing reopened worker"
        _assert_success(worker.stop)
        _wait(lambda: getattr(host.inspect(attempt), "load", None) == "not-found")
        collected = supervise(reader, host, req, owner)
        assert collected is Verdict.COMPLETE, "Lost collected outcome"
        print(worker.stop, "collected")
        _foreign_unit(host, worker, lambda: supervise(reader, host, req, owner))
        assert reader.worker(attempt.job) == worker, "Adopted replacement service"
        return worker


def _stale_finalizer(host: adapter.UserServices, worker: Worker) -> None:
    """Execute the installed private module in a distinct test-owned service."""
    attempt = Attempt(worker.attempt.job, 2)
    before = host.inspect(attempt)
    assert before, "Missing test unit observation"
    assert before.load == "not-found", "Test unit unavailable"
    canary = secrets.token_hex(16)
    command = adapter._systemd_run(
        "--user",
        "--collect",
        "--wait",
        "--pipe",
        "--quiet",
        f"--unit={unit_name(attempt)}",
        "--property=RuntimeMaxSec=10s",
        "--expand-environment=yes",
        "--",
        "/usr/bin/env",
        "-i",
        "INVOCATION_ID=${INVOCATION_ID}",
        f"SERVICE_RESULT={canary}",
        "EXIT_STATUS=0",
        sys.executable,
        "-I",
        "-m",
        "khufu.worker",
        "finalize",
        str(host.directory),
        attempt.job.value.hex(),
        str(attempt.number),
    )
    reply = asyncio.run(adapter._run(command, adapter.START_SECONDS))
    _wait(lambda: getattr(host.inspect(attempt), "load", None) == "not-found")
    assert reply, "No test service response"
    assert reply.exit_code == 7, "Stale finalizer exit changed"
    assert not reply.stdout, "Unexpected machine output"
    output = reply.stderr or ""
    assert canary not in output, "Environment leak"
    assert str(host.directory) not in output, "Private path leak"
    assert "FINALIZER_STALE" in output, "No private stale diagnostic"
    message = json.loads(output[output.index("{") :])
    expected = {
        "operation": "finalize",
        "state": "rejected",
        "attempt": 2,
        "reason": "FINALIZER_STALE",
    }
    assert message == {"message": "supervision", "fields": expected}, "Unsafe event"
    with ledger(host.directory) as reader:
        assert reader.worker(attempt.job) == worker, "Stale finalizer changed worker"
    print(unit_name(attempt), "FINALIZER_STALE exit 7 collected")


def _timer_absent(timer: str) -> bool:
    """Check that the test-owned name is available before use and after expiry.

    Returns
    -------
    bool
        True only after a successful manager read confirming absence.
    """
    query = _systemctl("--user", "show", timer, "--property=LoadState")
    reply = asyncio.run(adapter._run(query, adapter.INSPECT_SECONDS))
    return bool(
        reply
        and reply.exit_code == 0
        and (reply.stdout or "").strip() == "LoadState=not-found"
    )


def _assert_orphan(replay: cabc.Callable[[], object], case: str) -> None:
    """Require a fresh replay for each independently observed identity."""
    assert replay() is Verdict.ORPHAN, f"Trusted {case}"


def _foreign_unit(
    host: adapter.UserServices, worker: Worker, replay: cabc.Callable[[], object]
) -> None:
    """Observe the collected name under an unrelated, self-expiring invocation."""
    attempt = worker.attempt
    timer = unit_name(attempt).removesuffix(".service") + ".timer"
    assert _timer_absent(timer), "Timer name unavailable"
    before = host.inspect(attempt)
    assert before, "No before evidence"
    assert before.load == "not-found", "Service name unavailable"
    command = adapter._systemd_run(
        "--user",
        "--collect",
        f"--unit={unit_name(attempt)}",
        "--on-active=4s",
        "--timer-property=AccuracySec=100ms",
        "--timer-property=RemainAfterElapse=no",
        "--",
        "/usr/bin/sleep",
        "3",
    )
    reply = asyncio.run(adapter._run(command, adapter.START_SECONDS))
    assert reply, "No reply evidence"
    assert reply.exit_code == 0, "Test service unavailable"
    pending = host.inspect(attempt)
    assert pending, "No pending evidence"
    assert pending.load == "loaded", "Missing pending service"
    assert not pending.invocation, "Expected an empty manager identity"
    _assert_orphan(replay, "missing identity")
    _wait(lambda: getattr(host.inspect(attempt), "active", None) == "active")
    active = host.inspect(attempt)
    assert active, "No active evidence"
    assert active.active == "active", "Replacement not running"
    assert active.matches(active.invocation), "Missing active invocation"
    assert active.invocation != worker.invocation, "Invocation reused"
    _assert_orphan(replay, "replacement")
    print("empty and conflicting manager identities rejected", active.invocation)
    _wait(lambda: getattr(host.inspect(attempt), "load", None) == "not-found")
    _wait(lambda: _timer_absent(timer))


def _assert_success(stop: Stop | None) -> None:
    """Require the persisted event to identify a successful zero exit."""
    assert stop, "Missing finalizer"
    assert stop.event, "Lost event identity"
    expected = Stop("success", "0", stop.event)
    assert stop == expected, "Wrong stop result"


def main() -> None:
    """Dispatch only the witness and its independent observer."""
    if sys.argv[1] == "observe":
        job = restore_digest(bytes.fromhex(sys.argv[3]))
        _observe(Path(sys.argv[2]), Attempt(job))
        return
    with tempfile.TemporaryDirectory(dir=sys.argv[1]) as private:
        path = Path(private)
        path.chmod(0o700)
        witness(path)
    assert not path.exists(), "Fixture directory still present"


if __name__ == "__main__":
    main()
