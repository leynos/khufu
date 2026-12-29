"""Public job controls through the registered parser and shared response writer.

Use a private state root with real on-disk receipts. These checks cover CLI
semantics independently of the worker and systemd process tests.
"""

import contextlib
import dataclasses as dc
import io
import json
import os
import pathlib
import sys
import typing as typ
from unittest import mock

import pytest
from pytest_bdd import given, scenario, then, when

from khufu.adapters.ledger import ledger, read_ledger
from khufu.adapters.mutation_lock import EnvironmentLocks
from khufu.application.jobs import advance, recover
from khufu.application.submission import submit
from khufu.console import main
from khufu.domain.jobs import State
from khufu.domain.ledger import Digest, Job
from khufu.domain.submission import Receipt
from tests.submission_fixture import MANAGER, REQUEST, pending_job


@pytest.fixture
def state(tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> pathlib.Path:
    """Isolate observer and configuration effects.

    Returns
    -------
    Path
        New ledger location with independent profile configuration.
    """
    from khufu.adapters.commands.supervision import UserServices
    from khufu.domain.supervision import Observation

    absent = Observation("not-found", "inactive", "success", "")
    monkeypatch.setattr(UserServices, "inspect", mock.Mock(return_value=absent))
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    monkeypatch.delenv("KHUFU_PROFILE", raising=False)
    (tmp_path / "cluster").write_bytes(os.urandom(16))
    return tmp_path / "khufu"


@pytest.fixture
def job(state: pathlib.Path) -> Job:
    """Register a real pending job before invoking a separate reader.

    Returns
    -------
    Job
        A durable identity suitable for public lookup.
    """
    return pending_job(state)


def _name(job: Job) -> str:
    """Construct the expected wire ID independently of command rendering.

    Returns
    -------
    str
        The exact identity from the durable receipt.
    """
    return f"job_{job.job.value.hex()}"


def _call(code: int, *args: str) -> dict[str, typ.Any]:
    """Parse, invoke and check the single expected output channel.

    Returns
    -------
    dict
        A public envelope without prompts, colours or mixed channels.
    """
    sentinel = pathlib.Path(os.environ["XDG_STATE_HOME"]) / "cluster"
    before = sentinel.read_bytes() if args[:2] == ("jobs", "prune") else None
    output = io.StringIO()
    errors = io.StringIO()
    with (
        contextlib.redirect_stdout(output),
        contextlib.redirect_stderr(errors),
        mock.patch.object(sys, "argv", ["khufu", *args]),
    ):
        assert main() == code, (output.getvalue(), errors.getvalue())
    if before is not None:
        assert sentinel.read_bytes() == before, "Prune altered cluster sentinel"
    channels = (output.getvalue(), errors.getvalue())
    assert bool(channels[0]) == (code == 0), "Wrong stdout channel"
    assert bool(channels[1]) == (code != 0), "Wrong stderr channel"
    document = "".join(channels)
    assert "\x1b" not in document, "ANSI in machine response"
    assert document.count("\n") == 1, "Unexpected framing"
    return json.loads(document)


def test_no_ledger(state: pathlib.Path) -> None:
    """Read-only requests never create storage or manufacture a service."""
    assert _call(0, "jobs", "list")["result"] == {"items": []}, "Nonempty host"
    _call(4, "jobs", "get", "job_" + "0" * 64)
    _call(2, "jobs", "get", "job_93bd")
    _call(6, "jobs", "prune")
    assert not state.exists(), "Created a ledger on read"


@pytest.mark.parametrize(
    ("terminal", "code"),
    [
        (State.SUCCEEDED, 0),
        (State.CANCELLED, 7),
        (State.FAILED, 7),
        (State.TIMED_OUT, 9),
        (State.INTERRUPTED, 10),
    ],
)
def test_wait_outcome(
    state: pathlib.Path, job: Job, terminal: State, code: int
) -> None:
    """Plain retrieval always succeeds while a waiter propagates the result."""
    with ledger(state) as store:
        advance(store, job.job, State.RUNNING)
        advance(store, job.job, terminal)
    query = ("jobs", "get", _name(job))
    plain = _call(0, *query)
    assert plain["result"] == {"state": terminal.value}, "Wrong terminal state"
    waited = _call(code, *query, "--wait")
    assert _name(job) in json.dumps(waited), "Missing job identity"


def test_observer_exit(state: pathlib.Path, job: Job) -> None:
    """Deadline expiry and observer interruption never mutate the worker."""
    query = ("jobs", "get", _name(job))
    with ledger(state) as writer, writer.transaction():
        timeout = _call(9, *query, "--wait-timeout", "1ms")
        assert "WAIT_TIMEOUT" in json.dumps(timeout), "Wrong timeout"
        with mock.patch("khufu.cli.jobs.observe", side_effect=KeyboardInterrupt):
            _call(130, *query, "--wait")
    with read_ledger(state) as reader:
        assert not reader.history(job.job), "Observer wrote history"
    _call(2, *query, "--wait-timeout", "0s")
    _call(2, *query, "--wait=false", "--wait-timeout", "1s")


def _second_job(state: pathlib.Path) -> Job:
    """Add an independently keyed submission to an existing environment.

    Returns
    -------
    Job
        The second durable owner.
    """
    with ledger(state) as store:
        extra = dc.replace(REQUEST, key=Digest.of(b"other"))
        result = submit(store, extra, MANAGER, MANAGER)
        assert isinstance(result, Receipt), "Second submission refused"
        assert result.created, "Expected distinct job"
        return result.job


def test_retention_and_cursor(state: pathlib.Path, job: Job) -> None:
    """Pruning invalidates a continuation without deleting an idempotency key."""
    second = _second_job(state)
    command = ("jobs", "list", "--limit", "1")
    page = _call(0, *command)
    cursor = page["next_cursor"]
    following = _call(0, *command, "--cursor", cursor)
    items = page["result"]["items"] + following["result"]["items"]
    assert items == sorted((_name(job), _name(second))), "Unstable job order"
    prune = ("jobs", "prune", "--job", _name(job))
    _call(6, *prune)
    _call(0, "jobs", "cancel", _name(job))
    _call(0, *prune)
    _call(4, "jobs", "get", _name(job))
    _call(5, *command, "--cursor", cursor)
    with ledger(state) as store:
        replay = submit(store, REQUEST, MANAGER, MANAGER)
        assert isinstance(replay, Receipt), "Lost submission"
        assert not replay.created, "Prune reopened dispatch"
    assert (state.parent / "cluster").exists(), "Infrastructure removed"


def test_resume_profile_and_lock(
    state: pathlib.Path, job: Job, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A profile budget reaches recovery without changing observation deadlines."""
    command = ("jobs", "resume", _name(job))
    with ledger(state) as store:
        advance(store, job.job, State.INTERRUPTED)
    _call(0, "profile", "create", "local", "--deadline-seconds", "7")
    monkeypatch.setitem(os.environ, "KHUFU_PROFILE", "local")
    preview = _call(0, *command, "--dry-run")["result"]
    assert preview["timeout_seconds"] == 7, "Profile deadline ignored"
    assert preview["source"] == "profile", "Lost provenance"
    with EnvironmentLocks(state).hold(job.environment, 0):
        busy = _call(5, *command, "--timeout", "1ms")
        assert "JOB_BUSY" in json.dumps(busy), "Lock expiry misclassified"
    with read_ledger(state) as reader:
        assert recover(reader, job.job).state is State.INTERRUPTED, "Premature replay"
    _call(10, *command, "--idempotency-key", "recover-a")
    _call(10, *command, "--idempotency-key", "recover-a")
    with read_ledger(state) as reader:
        assert recover(reader, job.job).state is State.INDETERMINATE, "Repeated effect"


def test_resume_validation(state: pathlib.Path, job: Job) -> None:
    """Invalid options fail before writing recovery intent or acquiring a lock."""
    query = ("jobs", "resume", _name(job))
    with ledger(state) as store:
        advance(store, job.job, State.INTERRUPTED)
    _call(2, *query, "--wait-timeout", "1s", "--wait=false")
    _call(2, *query, "--timeout", "1.5d")
    _call(2, *query, "--idempotency-key", " ")
    with read_ledger(state) as reader:
        assert reader.history(job.job) == (State.INTERRUPTED,), (
            "Invalid input advanced job"
        )


def test_key_conflict(state: pathlib.Path, job: Job) -> None:
    """The same recovery key cannot authorize another job in this environment."""
    with ledger(state) as store:
        other = submit(
            store, dc.replace(REQUEST, key=Digest.of(b"other-key")), MANAGER, MANAGER
        )
        assert isinstance(other, Receipt), "Second submission refused"
        advance(store, job.job, State.INTERRUPTED)
        advance(store, other.job.job, State.INTERRUPTED)
    key = ("--idempotency-key", "one-recovery-key")
    _call(10, "jobs", "resume", _name(job), *key)
    _call(5, "jobs", "resume", _name(other.job), *key)
    with read_ledger(state) as reader:
        assert recover(reader, other.job.job).state is State.INTERRUPTED, "Key rebound"


def test_pending_cancellation(state: pathlib.Path, job: Job) -> None:
    """A missing worker record cannot authorize a fabricated cancellation."""
    with ledger(state) as store:
        advance(store, job.job, State.RUNNING)
    response = _call(10, "jobs", "cancel", _name(job))
    assert response["error"]["code"] == "CANCELLATION_UNCONFIRMED", "Silent loss"


def test_untrusted_root(state: pathlib.Path, job: Job) -> None:
    """Unsafe permissions never disclose internal storage locations."""
    state.chmod(0o755)
    response = _call(6, "jobs", "get", _name(job))
    assert response["error"]["code"] == "JOB_STORAGE", "Untrusted storage"
    assert str(state) not in json.dumps(response), "Exposed private path"


@scenario(
    "features/job_observers.feature", "Waiting and cancellation remain separate choices"
)
def test_independent_observer() -> None:
    """Exercise all user decisions against a single durable identity."""


@given("a queued job with a durable identity")
def pending(job: Job) -> None:
    """Confirm the public list and submission refer to the same job."""
    assert _call(0, "jobs", "list")["result"]["items"] == [_name(job)], (
        "Missing receipt"
    )


@when("its observer reaches the wait deadline")
def expire(job: Job) -> None:
    """Expire a bounded waiter before a worker has started."""
    _call(9, "jobs", "get", _name(job), "--wait", "--wait-timeout", "1ms")


@then("the job still reports queued")
def still_queued(job: Job) -> None:
    """Reopen the durable state after the observer expired."""
    state = _call(0, "jobs", "get", _name(job))["result"]["state"]
    assert state == "queued", "Observer changed the job"


@when("the user explicitly cancels that job")
def cancel_pending(job: Job) -> None:
    """Cancel only the selected pre-dispatch job."""
    _call(0, "jobs", "cancel", _name(job))


@then("the job reports cancelled and the waiter reports failure")
def cancelled_result(job: Job) -> None:
    """Distinguish a plain read from a terminal wait."""
    command = ("jobs", "get", _name(job))
    assert _call(0, *command)["result"]["state"] == "cancelled", "Not cancelled"
    assert _call(7, *command, "--wait")["error"]["code"] == "JOB_CANCELLED", (
        "Wrong failure"
    )


@then("pruning requires an exact selection")
def prune_selected(job: Job) -> None:
    """Reject implicit deletion before removing the terminated history."""
    _call(6, "jobs", "prune")
    _call(0, "jobs", "prune", "--job", _name(job))
    _call(4, "jobs", "get", _name(job))


def test_bad_resume_profile(
    state: pathlib.Path, job: Job, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A missing selected profile cannot advance an interrupted job."""
    monkeypatch.setitem(os.environ, "KHUFU_PROFILE", "absent")
    result = _call(2, "jobs", "resume", _name(job))
    assert result["error"]["code"] == "INVALID_JOB_PROFILE", "Wrong profile diagnostic"
    with read_ledger(state) as reader:
        assert not reader.history(job.job), "Changed job with missing profile"


def test_resume_terminal_wait(state: pathlib.Path, job: Job) -> None:
    """Reattaching to a failed job propagates its result only with waiting."""
    with ledger(state) as store:
        advance(store, job.job, State.RUNNING)
        advance(store, job.job, State.FAILED)
    lookup = ("jobs", "resume", _name(job))
    assert _call(0, *lookup)["result"]["state"] == "failed", "Lost prior outcome"
    assert _call(7, *lookup, "--wait")["error"]["code"] == "JOB_FAILED", (
        "Wait lost failure"
    )
    with read_ledger(state) as reader:
        assert reader.history(job.job) == (State.RUNNING, State.FAILED), "Replayed job"


def test_invalid_profile_budget(job: Job, monkeypatch: pytest.MonkeyPatch) -> None:
    """An invalid environment setting is never echoed into a response."""
    invalid = "budget-canary"
    monkeypatch.setenv("KHUFU_DEADLINE_SECONDS", invalid)
    refusal = _call(2, "jobs", "resume", _name(job), "--dry-run")
    assert invalid not in json.dumps(refusal), "Leaked invalid setting"


@pytest.mark.parametrize(
    ("code", "reason"), [(6, "JOB_ORPHAN"), (10, "JOB_INSPECTION_UNAVAILABLE")]
)
def test_prune_foreign_service(
    state: pathlib.Path, job: Job, code: int, reason: str
) -> None:
    """Foreign or uninspectable services prevent deletion of terminal history."""
    from khufu.adapters.commands.supervision import UserServices
    from khufu.domain.supervision import Attempt, Observation
    from tests.submission_fixture import snapshot

    with ledger(state) as store:
        advance(store, job.job, State.CANCELLED)
    before = snapshot(state)
    seen = Observation("loaded", "active", "success", "c" * 32) if code == 6 else None
    with mock.patch.object(UserServices, "inspect", return_value=seen) as read:
        result = _call(code, "jobs", "prune", "--job", _name(job))
    read.assert_called_once_with(Attempt(job.job))
    assert result["error"]["code"] == reason, "Inspection not classified"
    assert result["error"]["retryable"] is (seen is None), "Wrong retry advice"
    assert snapshot(state) == before, "Foreign service caused a deletion"


def test_prune_shared_artefact(state: pathlib.Path, job: Job) -> None:
    """Delete selected references while retaining another job's identical digest."""
    from khufu.application.ledger import append
    from khufu.domain.jobs import Result
    from khufu.domain.ledger import Artefact, Step
    from tests.job_fixture import FIRST, observed

    shared = Digest.of(b"shared")
    private = Digest.of(b"private")
    events = []
    second = _second_job(state)
    with ledger(state) as store:
        for owner in (job, second):
            step = Digest.of(owner.job.value)
            append(store, Step(step, owner.job))
            advance(store, owner.job, State.RUNNING)
            advance(store, owner.job, dc.replace(FIRST, step=step))
            advance(store, owner.job, dc.replace(observed(Result.SUCCESS), step=step))
            event = store.events(owner.job)[-1].event
            append(store, Artefact(shared, event))
            events.append(event)
        selected, kept = events
        append(store, Artefact(private, selected))
        advance(store, job.job, State.SUCCEEDED)
        assert set(store.artefacts(selected)) == {
            Artefact(shared, selected),
            Artefact(private, selected),
        }, "Missing selected evidence"
    result_doc = _call(0, "jobs", "prune", "--job", _name(job))
    assert result_doc["result"]["pruned"], "No deletion"
    with read_ledger(state) as reader:
        assert not reader.artefacts(selected), "Selected references retained"
        assert reader.artefacts(kept) == (Artefact(shared, kept),), "Shared digest lost"
        assert reader.job_ids() == (second.job,), "Wrong retained owner"
