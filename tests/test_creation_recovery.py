"""Reopen creation history after losing a controlled worker at each boundary."""

import asyncio
import dataclasses as dc
import json
import os
import sys
import typing as typ
from pathlib import Path
from unittest import mock

import pytest
from cuprum import sh
from cuprum.catalogue import ProgramCatalogue, ProjectSettings
from cuprum.context import scoped
from cuprum.program import Program

from khufu import console
from khufu.adapters.ledger import ledger
from khufu.adapters.mutation_lock import EnvironmentLocks
from khufu.application import creation_job as creation
from khufu.application import lifecycle, submission, supervision
from khufu.application.jobs import record_change, recover
from khufu.domain import jobs
from khufu.domain import ledger as m
from khufu.domain.submission import Manager, Receipt
from khufu.domain.supervision import Attempt, Observation, Stop, Worker
from tests.test_environment_create import _request

if typ.TYPE_CHECKING:
    from khufu.ports.supervision import CreationStore

_INVOCATION = "b" * 32
_ACTIVE = Observation("loaded", "active", "success", _INVOCATION)
_LOST = 71
_KEY = m.Digest.of(b"create")


async def _launch(path: Path, boundary: str) -> int | None:
    """Start a fresh interpreter outside the coverage worker's frozen imports.

    Returns
    -------
    int | None
        Exit code, or no code if the process did not exit normally.
    """
    python = Program(sys.executable)
    catalogue = ProgramCatalogue(
        projects=[ProjectSettings("creation-tests", (python,), (), ())]
    )
    with scoped(allowlist=frozenset({python})):
        command = sh.make(python, catalogue=catalogue)(
            "-m", "tests.test_creation_recovery", str(path), boundary
        )
        timeout = 5 if boundary == "effect" else 15
        result = await asyncio.wait_for(command.run(), timeout=timeout)
    return result.exit_code


def _effect(path: Path) -> None:
    """Leave a counter outside the ledger as a test-only kind substitute."""
    with (path / "counter").open("ab") as stream:
        stream.write(b"x")


def _lose(*_args: object) -> typ.Never:
    """Drop the process without unwinding the active transaction."""
    os._exit(_LOST)


def _claim(
    store: CreationStore, boundary: str, key: m.Digest = _KEY, name: str = "preview"
) -> Worker:
    """Stop at a reservation boundary or claim the worker.

    Returns
    -------
    Worker
        Owner of the running job.
    """
    candidate = dc.replace(_request(), environment_id=name)
    request = creation.request(candidate, key)
    manager = Manager(request.plan.environment, 1000)
    if boundary == "before-submit":
        _lose()
    receipt = creation.submit(
        store, creation.Candidate(candidate, key), manager, manager
    )
    assert isinstance(receipt, Receipt), "Missing reservation"
    assert receipt.created, "Replayed reservation"
    if boundary == "queued":
        _lose()
    invocation = (
        _INVOCATION
        if key == _KEY and name == "preview"
        else receipt.job.job.value.hex()[:32]
    )
    owner = Worker(Attempt(receipt.job.job), invocation)
    with store.transaction():
        store.save_worker(owner)
    assert supervision.claim(
        store, owner.attempt, invocation, dc.replace(_ACTIVE, invocation=invocation)
    ), "Claim"
    return owner


def _interrupt_commit(
    store: CreationStore, job: m.Digest, run: jobs.Run, change: jobs.Change
) -> jobs.Run:
    """Lose the worker after writing an observation inside the transaction.

    Returns
    -------
    jobs.Run
        The normal projection for changes preceding the observation.
    """
    updated = record_change(store, job, run, change)
    if isinstance(change, jobs.Observation):
        _lose()
    return updated


def _worker(path: Path, boundary: str) -> None:
    """Run a controlled worker using the actual submission and claim contracts."""
    with ledger(path) as store:
        owner = _claim(store, boundary)
        if boundary == "before-intent":
            _lose()

        async def child(*_args: object) -> int:
            """Check committed intent from a second connection before invocation.

            Returns
            -------
            int
                Controlled process exit status.
            """
            if boundary == "after-intent":
                _lose()
            with ledger(path) as reader:
                (attempt,) = recover(reader, owner.attempt.job).attempts
                assert attempt.outcome is None, "Premature outcome"
            assert await _launch(path, "effect") == 0, "Controlled effect failed"
            if boundary == "after-invoke":
                _lose()
            return 7 if boundary == "nonzero" else 0

        work = creation.Work(_request(), _KEY, owner)
        if boundary == "before-outcome":
            with mock.patch.object(
                creation.job_history, "record_change", _interrupt_commit
            ):
                service = creation.CreationWorker(store, EnvironmentLocks(path))
                asyncio.run(service.execute(work, child))
        service = creation.CreationWorker(store, EnvironmentLocks(path))
        asyncio.run(service.execute(work, child))
        _lose()


@pytest.mark.parametrize(
    "boundary",
    [
        "before-submit",
        "queued",
        "before-intent",
        "after-intent",
        "after-invoke",
        "before-outcome",
        "zero",
        "nonzero",
    ],
)
@pytest.mark.parametrize("termination", ["process", "exception"])
def test_worker_loss(tmp_path: Path, boundary: str, termination: str) -> None:
    """Explicit transaction rollback and abrupt process loss must agree."""
    if termination == "process":
        status = asyncio.run(_launch(tmp_path, boundary))
        assert status == _LOST, "Did not reach loss boundary"
    else:
        interruption = InterruptedError("controlled worker interruption")
        with (
            mock.patch(f"{__name__}._lose", side_effect=interruption) as interrupt,
            pytest.raises(InterruptedError) as caught,
        ):
            _worker(tmp_path, boundary)
        assert caught.value is interruption, "Unrelated interruption"
        interrupt.assert_called_once()
    request = creation.request(_request(), _KEY)
    manager = Manager(request.plan.environment, 1000)
    with ledger(tmp_path) as store:
        found = store.find_submission(request)
        if boundary == "before-submit":
            assert found is None, "Premature job"
        else:
            assert found, "Lost job"
            job, plan = found
            assert plan == request.plan, "Wrong plan"
            replay = submission.submit(store, request, manager, manager)
            assert replay == Receipt(job, created=False), "Replayed create"
            _restart(tmp_path, job, boundary)
    counter = tmp_path / "counter"
    if boundary in {"after-invoke", "before-outcome", "zero", "nonzero"}:
        assert counter.read_bytes() == b"x", "Lost or repeated kind"
    else:
        assert not counter.exists(), "Premature kind"


def _restart(path: Path, job: m.Job, boundary: str) -> None:
    """Finalize the lost worker and replay recovery twice across connections."""
    with ledger(path) as store:
        if boundary == "queued":
            assert store.worker(job.job) is None, "Premature worker"
            assert lifecycle.resume(store, job) is jobs.State.QUEUED, "Started job"
            return
        stop = Stop("signal", "KILL", "c" * 32)
        assert supervision.finalize(store, Attempt(job.job), _INVOCATION, stop), "Stop"
        original = recover(store, job.job)
        assert len(original.attempts) == int(boundary != "before-intent"), "Intent"
    for _ in range(2):
        with ledger(path) as store:
            state = lifecycle.resume(store, job)
            run = recover(store, job.job)
            expected = (
                jobs.State.FAILED
                if boundary == "before-intent"
                else jobs.State.INDETERMINATE
            )
            assert state is run.state is expected, "False readiness"
            if original.attempts:
                (attempt,) = run.attempts
                assert attempt.intent == original.attempts[0].intent, "Intent lost"
                _check_reply(attempt.outcome, boundary)


def _check_reply(outcome: jobs.Observation | None, boundary: str) -> None:
    """Only committed replies survive, and neither status proves ownership."""
    if boundary in {"zero", "nonzero"}:
        assert outcome, "Lost child reply"
        assert outcome.result is jobs.Result.AMBIGUOUS, "Ownership"
        status = 7 if boundary == "nonzero" else 0
        assert outcome.evidence == m.Digest.of(f"kind.exit:{status}".encode()), (
            "Wrong command evidence"
        )
    else:
        assert outcome is None, "Invented observation"


def test_unavailable(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """The public operation cannot reserve or launch even on a configured host."""
    with (
        mock.patch("sys.argv", ["khufu", "environment", "create", "--json"]),
        mock.patch.object(submission, "submit") as submit,
        mock.patch("subprocess.Popen", side_effect=AssertionError) as launch,
    ):
        status = console.main(env={"XDG_STATE_HOME": str(tmp_path)})
    assert status == 4, "Unexpected availability"
    code = json.loads(capsys.readouterr().err)["error"]["code"]
    assert code == "COMMAND_UNAVAILABLE", "Wrong machine response"
    submit.assert_not_called()
    launch.assert_not_called()
    assert not list(tmp_path.iterdir()), "Unavailable request created state"


@pytest.mark.parametrize("fault", ["key", "owner", "status", "cancel"])
def test_worker_guard(tmp_path: Path, fault: str) -> None:
    """Mismatched identities and untrusted outcomes cannot attest readiness."""
    with ledger(tmp_path) as store:
        owner = _claim(store, "running")
        job = owner.attempt.job
        work = creation.Work(_request(), _KEY, owner)
        if fault == "key":
            work = dc.replace(work, key=m.Digest.of(b"foreign"))
        if fault == "owner":
            work = dc.replace(work, owner=dc.replace(owner, invocation="a" * 32))
        if fault == "cancel":
            with store.transaction():
                store.request_cancel(job)
        child = mock.AsyncMock(return_value=True)
        service = creation.CreationWorker(store, EnvironmentLocks(tmp_path))
        with pytest.raises(jobs.TransitionError):
            asyncio.run(service.execute(work, child))
        run = recover(store, job)
        if fault == "status":
            child.assert_awaited_once()
            assert run.attempts[0].outcome is None, "Accepted a Boolean exit"
            service = creation.CreationWorker(store, EnvironmentLocks(tmp_path))
            with pytest.raises(jobs.TransitionError):
                asyncio.run(service.execute(work, child))
            child.assert_awaited_once()
        else:
            child.assert_not_awaited()
            assert not run.attempts, "Reserved foreign work"


def test_cancel_after_dispatch(tmp_path: Path) -> None:
    """An independently committed cancellation invalidates even a zero reply."""
    with ledger(tmp_path) as store:
        owner = _claim(store, "running")
        work = creation.Work(_request(), _KEY, owner)
        job = owner.attempt.job

        async def cancel(*_args: object) -> int:
            """Cancel the active worker after observing the committed intent.

            Returns
            -------
            int
                A zero status that must not be recorded as confirmation.
            """
            with ledger(tmp_path) as observer, observer.transaction():
                (pending,) = recover(observer, job).attempts
                assert pending.outcome is None, "Premature reply"
                await asyncio.to_thread(_effect, tmp_path)
                observer.request_cancel(job)
            return 0

        service = creation.CreationWorker(store, EnvironmentLocks(tmp_path))
        with pytest.raises(jobs.TransitionError):
            asyncio.run(service.execute(work, cancel))
        (attempt,) = recover(store, job).attempts
        assert attempt.outcome is None, "Recorded a cancelled reply"
        assert store.cancelling(job), "Lost independent cancellation"
        assert (tmp_path / "counter").read_bytes() == b"x", "Missed effect"


if __name__ == "__main__":
    if sys.argv[2] == "effect":
        _effect(Path(sys.argv[1]))
    else:
        _worker(Path(sys.argv[1]), sys.argv[2])
