"""Real, opt-in installed CLI witness run with a private directory argument.

The observer is interrupted only after its ledger descriptor has been seen.
The worker stays under the user service manager for the whole experiment.
"""

import asyncio
import contextlib
import json
import os
import signal
import sqlite3
import sys
import tempfile
import typing as typ
from pathlib import Path
from unittest import mock

import khufu
from khufu.adapters.commands import service_argv
from khufu.adapters.commands.supervision import UserServices
from khufu.adapters.ledger import ledger
from khufu.adapters.ledger_schema import restore_digest
from khufu.application.jobs import advance
from khufu.application.ledger import append
from khufu.application.supervision import supervise
from khufu.cli.descriptors import COMMANDS
from khufu.cli.examples import JOB_ID
from khufu.domain.jobs import State
from khufu.domain.ledger import Digest, Environment, Idempotency, Job, Plan
from khufu.domain.submission import Manager, Request
from khufu.domain.supervision import Attempt, Load, Verdict
from tests.test_supervision_wheel import _wait


async def _connected(pid: int, database: Path) -> None:
    """Wait for the independent observer to open this exact ledger."""
    directory = Path(f"/proc/{pid}/fd")
    assert await asyncio.to_thread(database.is_file), "Missing regular ledger"
    await asyncio.to_thread(
        _wait,
        lambda: any(
            path.resolve() == database and path.samefile(database)
            for path in directory.iterdir()
        ),
    )


async def _command(expected: int, *args: str) -> dict[str, typ.Any]:
    """Invoke only the installed executable with singleton channel assertions.

    Returns
    -------
    dict
        A decoded public response from the right output stream.
    """
    return json.loads(await _exchange(expected, *args))


async def _exchange(expected: int, *args: str) -> bytes:
    """Collect a single installed command response and reap its child.

    Returns
    -------
    bytes
        For example, abrupt observer loss yields no response at all.
    """
    marker = Path(os.environ["XDG_STATE_HOME"]) / "cluster"
    token = os.urandom(16)
    if args[:2] == ("jobs", "prune"):
        marker.write_bytes(token)
    child = await asyncio.create_subprocess_exec(
        str(Path(sys.executable).with_name("khufu")),
        *args,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    try:
        if expected in {130, -signal.SIGKILL}:
            await _connected(
                child.pid, Path(os.environ["XDG_STATE_HOME"]) / "khufu" / "ledger.db"
            )
            child.send_signal(
                signal.SIGKILL if expected == -signal.SIGKILL else signal.SIGINT
            )
        out, err = await asyncio.wait_for(child.communicate(), 10)
        if args[:2] == ("jobs", "prune"):
            assert marker.read_bytes() == token, "Installed prune altered cluster"
        assert child.returncode == expected, (child.returncode, expected)
        assert not (out if expected else err), "Mixed output"
        return err if expected else out
    finally:
        if child.returncode is None:
            child.kill()
            await asyncio.wait_for(child.wait(), 5)


if typ.TYPE_CHECKING:
    from khufu.ports.supervision import WorkerStore


def _contend(store: WorkerStore, host: UserServices, request: Request) -> None:
    """Require a second production service to time out before any effect."""
    env = request.plan.environment
    contender = Request(request.plan, request.operation, Digest(b"contender"))
    supervise(store, host, contender, Manager(env, os.getuid()))
    key = store.lookup(Idempotency, env, contender.scope, contender.key)
    assert key, "Missing competing submission"
    _wait(lambda: getattr(store.worker(key.job), "stop", None))
    owner = store.worker(key.job)
    assert owner, "No competing worker"
    assert owner.stop, "No competing finalizer"
    assert (owner.stop.result, owner.stop.status) == ("exit-code", "5"), "Lock bypass"
    name = "job_" + key.job.value.hex()
    result = asyncio.run(_command(5, "jobs", "get", name, "--wait"))
    assert result["error"]["code"] == "JOB_BUSY", "Lock timeout misclassified"
    assert result["error"]["retryable"], "Conflict not retryable"
    _wait(lambda: getattr(host.inspect(owner.attempt), "load", None) is Load.ABSENT)
    print(name, "lock conflict", owner.invocation, "collected")


def _observers(
    store: WorkerStore, host: UserServices, attempt: Attempt, request: Request
) -> None:
    """Hold until three separately launched observers leave the worker intact."""
    directory = host.directory
    try:
        _wait((directory / "ready").exists)
        owner = store.worker(attempt.job)
        assert owner, "No claimed worker"
        _contend(store, host, request)
        query = ("jobs", "get", "job_" + attempt.job.value.hex(), "--wait")
        for code, options in (
            (9, ("--wait-timeout", "50ms")),
            (130, ()),
            (-signal.SIGKILL, ()),
        ):
            response = asyncio.run(_exchange(code, *query, *options))
            if code == -signal.SIGKILL:
                assert not response, "Killed reader produced a partial response"
            else:
                assert json.loads(response)["status"] == "error", (
                    "Missing failure envelope"
                )
            assert owner == store.worker(attempt.job), "Unexpected ownership change"
            assert owner.classify(host.inspect(attempt)) is Verdict.LIVE, "Lost service"
            print(code, owner.invocation, "active")
    finally:
        (directory / "release").touch()
        # Even a failed assertion must leave the ledger available to the finalizer.
        _wait(lambda: getattr(host.inspect(attempt), "load", None) is Load.ABSENT)


def _legacy(directory: Path, environment: str) -> None:
    """Create a private v4 fixture with a successful job for the examples."""
    directory.mkdir(mode=0o700)
    directory.chmod(0o700)
    env = restore_digest(bytes.fromhex(environment.removeprefix("env_")))
    job = restore_digest(bytes.fromhex(JOB_ID.removeprefix("job_")))
    plan = Plan(Digest(b"upgrade"), env)
    with ledger(directory) as store:
        append(store, Environment(env), plan, Job(job, plan.plan, env))
        advance(store, job, State.RUNNING)
        advance(store, job, State.SUCCEEDED)
    with contextlib.closing(sqlite3.connect(directory / "ledger.db")) as db, db:
        db.execute("DROP TABLE controls")
        db.execute("PRAGMA user_version=4")


def _upgrade(root: Path) -> None:
    """Exercise the writer upgrade before executing the published jobs examples."""
    examples = {
        cmd.path[-1]: cmd.examples[0] for cmd in COMMANDS if cmd.path[0] == "jobs"
    }
    directory = root / "khufu"
    listing = examples["list"]
    _legacy(directory, listing[listing.index("--environment") + 1])
    path = directory / "ledger.db"
    before = path.read_bytes()
    rejection = asyncio.run(_command(6, *listing))
    assert rejection["error"]["code"] == "JOB_STORAGE", "Legacy read was accepted"
    assert path.read_bytes() == before, "Reader migrated the ledger"
    with ledger(directory) as writer:
        assert writer.selected(bytes.fromhex(JOB_ID[4:])), "Upgrade dropped the job"
    page = asyncio.run(_command(0, *listing))
    assert page["result"]["items"] == [JOB_ID], "Lost migrated identity"
    for action in ("get", "resume", "cancel"):
        reply = asyncio.run(_command(0, *examples[action]))
        assert reply["result"]["state"] == "succeeded", "Changed migrated outcome"
    receipt = asyncio.run(_command(0, *examples["prune"]))
    assert receipt["result"]["pruned"], "Explicit retention failed"
    asyncio.run(_command(4, "jobs", "get", JOB_ID))
    print("v4 upgrade and five published job examples verified")


def witness(root: Path) -> None:
    """Verify observer exits followed by the same worker's durable success."""
    with (
        tempfile.TemporaryDirectory(dir=root) as legacy,
        mock.patch.dict(os.environ, {"XDG_STATE_HOME": legacy}),
    ):
        _upgrade(Path(legacy))
    directory = root / "khufu"
    directory.mkdir(mode=0o700)
    directory.chmod(0o700)
    host = UserServices(directory)
    env = Digest(b"episodic")
    req = Request(Plan(Digest(b"plan"), env), ("run", "create"), Digest(b"observer"))
    manager = Manager(env, os.getuid())
    with ledger(directory) as store:
        append(store, Environment(env), req.plan)
        with mock.patch.object(service_argv, "_ENTRY", "tests.test_jobs_barrier"):
            supervise(store, host, req, manager)
        key = store.lookup(Idempotency, env, req.scope, req.key)
        assert key, "No durable receipt"
        attempt = Attempt(key.job)
        name = "job_" + key.job.value.hex()
        query = ("jobs", "get", name, "--wait")
        _observers(store, host, attempt, req)
        _wait(lambda: getattr(store.worker(key.job), "stop", None))
        reply = asyncio.run(_command(0, *query))
        assert reply["result"]["state"] == "succeeded", "Missing terminal state"
        assert reply["job_id"] == name, "Wrong job observed"
        print(name, "succeeded", "collected")
    _controls(name)


def _controls(name: str) -> None:
    """Check all public control routes with the same installed command."""
    listing = asyncio.run(_command(0, "jobs", "list", "--limit", "2"))
    assert name in listing["result"]["items"], "Missing public identity"
    asyncio.run(_command(0, "profile", "create", "local", "--deadline-seconds", "7"))
    with mock.patch.dict(os.environ, {"KHUFU_PROFILE": "local"}):
        preview = asyncio.run(_command(0, "jobs", "resume", name, "--dry-run"))
        assert preview["result"]["source"] == "profile", "Profile not selected"
        assert preview["result"]["timeout_seconds"] == 7, "Budget lost"
    result = asyncio.run(_command(0, "jobs", "cancel", name))
    assert result["result"]["state"] == "succeeded", "Late cancellation won"
    asyncio.run(_command(6, "jobs", "prune"))
    asyncio.run(_command(0, "jobs", "prune", "--job", name))
    asyncio.run(_command(4, "jobs", "get", name))
    print("listed, previewed, retained success, pruned and confirmed missing")


def main() -> None:
    """Require a wheel import and clean up only the owned temporary state."""
    assert khufu.__file__, "Missing installation"
    assert Path(khufu.__file__).is_relative_to(sys.prefix), "Checkout import"
    with tempfile.TemporaryDirectory(dir=sys.argv[1]) as private:
        path = Path(private).resolve()
        path.chmod(0o700)
        os.environ["XDG_STATE_HOME"] = str(path)
        os.environ["XDG_CONFIG_HOME"] = str(path)
        witness(path)
    assert not path.exists(), "Left job witness behind"


if __name__ == "__main__":
    main()
