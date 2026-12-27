"""Run only with the installed wheel and finite verification task."""

import asyncio
import multiprocessing as mp
import os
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
from khufu.adapters.ledger import ledger
from khufu.application.jobs import recover
from khufu.application.ledger import append
from khufu.application.supervision import supervise
from khufu.domain.jobs import State
from khufu.domain.ledger import Digest, Environment, Idempotency, Plan
from khufu.domain.submission import Manager, Request
from khufu.domain.supervision import Attempt, Stop, Verdict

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
        "--user", "show", attempt.unit, "--property=Type,ControlGroup,CollectMode"
    )
    reply = asyncio.run(adapter._run(query, 5))
    assert reply, "No property response"
    assert reply.exit_code == 0, "Property request failed"
    values = (reply.stdout or "").splitlines()
    assert "Type=exec" in values, "Unexpected service type"
    assert "CollectMode=inactive-or-failed" in values, "Collection disabled"
    assert any(line.endswith("/" + attempt.unit) for line in values), (
        "Wrong service cgroup"
    )


def _detach(host: adapter.UserServices, attempt: Attempt) -> None:
    """Terminate only this process's child while the service remains held."""
    _properties(attempt)
    directory = host.directory
    observer = mp.get_context("spawn").Process(
        target=_observe, args=(directory, attempt)
    )
    observer.start()
    try:
        _wait((directory / "observing").exists)
    finally:
        observer.terminate()
        observer.join(3)
    assert observer.exitcode == -signal.SIGTERM, "Observer not terminated"
    with ledger(directory) as store:
        worker = store.worker(attempt.job)
        assert worker, "Missing attempt after termination"
        assert worker.classify(host.inspect(attempt)) is Verdict.LIVE, (
            "Worker lost on disconnect"
        )
        print(attempt.unit, worker.invocation, observer.exitcode, "active")


def witness(directory: Path) -> None:
    """Exercise one real worker, for example witness(private_path)."""
    assert khufu.__file__, "Missing package path"
    assert Path(khufu.__file__).is_relative_to(sys.prefix), "Checkout import"
    uid = os.getuid()
    group = Path(f"/sys/fs/cgroup/user.slice/user-{uid}.slice/user@{uid}.service")
    assert {"memory", "pids"} <= set(
        (group / "cgroup.controllers").read_text(encoding="utf-8").split()
    ), "Missing user delegation"
    host = adapter.UserServices(directory)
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
            attempt.unit,
            repr(result),
            host.inspect(attempt),
            flush=True,
        )
        try:
            _wait((directory / "ready").exists)
            assert supervise(store, host, req, owner) is Verdict.LIVE, (
                "Barrier released too early"
            )
            _detach(host, attempt)
        finally:
            (directory / "release").touch()
        _wait(lambda: getattr(store.worker(key.job), "stop", None))
    with ledger(directory) as reader:
        worker = reader.worker(attempt.job)
        assert worker, "Missing reopened worker"
        assert worker.stop == Stop("success", "0"), "Wrong stop result"
        _wait(lambda: getattr(host.inspect(attempt), "load", None) == "not-found")
        assert supervise(reader, host, req, owner) is Verdict.COMPLETE, (
            "Lost collected outcome"
        )
        print(worker.stop, "collected")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(dir=sys.argv[1]) as private:
        path = Path(private)
        path.chmod(0o700)
        witness(path)
    assert not path.exists(), "Fixture directory still present"
