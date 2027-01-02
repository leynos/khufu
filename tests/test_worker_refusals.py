"""Run private worker controls separately with the isolated installed wheel."""

import asyncio
import json
import secrets
import sys
import tempfile
import time
from concurrent import futures
from pathlib import Path

import khufu
from khufu.adapters.commands import supervision as adapter
from khufu.adapters.commands.service_argv import unit_name, worker_argv
from khufu.adapters.commands.worker_inputs import current_account
from khufu.adapters.ledger import ledger
from khufu.application.ledger import append
from khufu.domain.jobs import State
from khufu.domain.ledger import Digest, Environment, Job, Plan
from khufu.domain.supervision import Attempt, Load, Worker


def _observe(host: adapter.UserServices, attempt: Attempt, *, active: bool) -> str:
    """Wait for authenticated activity or confirmed collection.

    Returns
    -------
    str
        The actual invocation or the empty identity of an absent unit.

    Raises
    ------
    TimeoutError
        If the selected manager observation does not arrive.
    """
    deadline = time.monotonic() + 8
    while time.monotonic() < deadline:
        seen = host.inspect(attempt)
        if seen:
            running = seen.running and seen.matches(seen.invocation)
            ready = running if active else seen.load is Load.ABSENT
            if ready:
                return seen.invocation
        time.sleep(0.1)
    message = "manager observation expired"
    raise TimeoutError(message)


def _output(path: Path, reason: str, canary: str) -> None:
    """Read the worker streams directly without any systemd-run messages."""
    assert not (path / "out").read_bytes(), "Unexpected stdout"
    error = (path / "err").read_text(encoding="utf-8")
    if not reason:
        assert not error, "Matching claim emitted a refusal"
        return
    assert reason in error, "Missing worker refusal"
    assert canary not in error, "Environment leaked"
    assert str(path) not in error, "Directory leaked"
    assert len(error.splitlines()) == 1, "Unexpected diagnostic count"
    fields = {"operation": "worker", "state": "refused", "attempt": 1, "reason": reason}
    assert json.loads(error[error.index("{") :]) == {
        "message": "supervision",
        "fields": fields,
    }, "Wrong diagnostic"


def _launch(path: Path, unit: Attempt, reason: str, canary: str) -> None:
    """Capture only the installed worker streams in the private directory."""
    deadline = reason == "RECEIPT_DEADLINE"
    argv = worker_argv(path, Attempt(unit.job), current_account())
    payload = argv[argv.index("--") + 1 :]
    command = adapter._systemd_run(
        "--user",
        "--collect",
        "--wait",
        "--quiet",
        "--service-type=exec",
        f"--unit={unit_name(unit)}",
        "--expand-environment=yes",
        f"--property=RuntimeMaxSec={25 if deadline else 10}s",
        f"--property=StandardOutput=file:{path}/out",
        f"--property=StandardError=file:{path}/err",
        "--",
        *payload[:2],
        f"KHUFU_CANARY={canary}",
        *payload[2:],
    )
    reply = asyncio.run(adapter._run(command, 30 if deadline else 15))
    assert reply, "Missing exit evidence"
    assert reply.exit_code == 7, "Wrong worker exit"


def _reserve(path: Path) -> Attempt:
    """Create an independent queued job with no invocation.

    Returns
    -------
    Attempt
        The first attempt for this test only.
    """
    env, plan, job = (Digest(secrets.token_bytes(32)) for _ in range(3))
    attempt = Attempt(job)
    with ledger(path) as store:
        append(store, Environment(env), Plan(plan, env), Job(job, plan, env))
        with store.transaction():
            store.save_worker(Worker(attempt))
    return attempt


def exercise(path: Path, reason: str) -> None:
    """Run a bounded service without ExecStopPost and compare durable state."""
    attempt = _reserve(path)
    unit = Attempt(attempt.job, 2) if reason == "CGROUP_MISMATCH" else attempt
    host = adapter.UserServices(path)
    canary = secrets.token_hex(16)
    _observe(host, unit, active=False)
    owner = Worker(attempt)
    with futures.ThreadPoolExecutor(max_workers=1) as pool:
        running = pool.submit(_launch, path, unit, reason, canary)
        if unit == attempt:
            identity = _observe(host, unit, active=True)
            if reason != "RECEIPT_DEADLINE":
                owner = Worker(attempt, secrets.token_hex(16) if reason else identity)
                assert (owner.invocation == identity) == (not reason), (
                    "Receipt collision"
                )
                with ledger(path) as writer, writer.transaction():
                    writer.save_worker(owner)
        running.result()
    _observe(host, unit, active=False)
    with ledger(path) as reader:
        assert reader.worker(attempt.job) == owner, "Worker changed"
        expected = () if reason else (State.RUNNING,)
        assert reader.history(attempt.job) == expected, "Wrong claim result"
    _output(path, reason, canary)
    print(unit_name(unit), reason or "CLAIMED", "exit 7 collected")


if __name__ == "__main__":
    assert Path(khufu.__file__).is_relative_to(sys.prefix), "Checkout import"
    for case in ("CGROUP_MISMATCH", "CLAIM_REFUSED", "", "RECEIPT_DEADLINE"):
        with tempfile.TemporaryDirectory(dir=sys.argv[1]) as private:
            Path(private).chmod(0o700)
            exercise(Path(private), case)
