"""Generate job command histories and check durable states across reopens."""

import dataclasses as dc
import os
import tempfile
from pathlib import Path
from unittest import mock

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from khufu.adapters.commands.supervision import UserServices
from khufu.adapters.ledger import ledger, read_ledger
from khufu.adapters.mutation_lock import EnvironmentLocks
from khufu.application import jobs, submission
from khufu.domain.jobs import State
from khufu.domain.ledger import Digest, Job
from khufu.domain.submission import Receipt
from khufu.domain.supervision import Attempt, Observation, Stop, Worker
from tests.submission_fixture import MANAGER, REQUEST, seed, snapshot
from tests.test_jobs_commands import _call, _name

_PATHS = {
    State.QUEUED: (),
    State.RUNNING: (State.RUNNING,),
    State.SUCCEEDED: (State.RUNNING, State.SUCCEEDED),
    State.FAILED: (State.RUNNING, State.FAILED),
    State.CANCELLED: (State.CANCELLED,),
    State.TIMED_OUT: (State.RUNNING, State.TIMED_OUT),
    State.INTERRUPTED: (State.INTERRUPTED,),
    State.RECONCILING: (State.INTERRUPTED, State.RECONCILING),
    State.INDETERMINATE: (State.INTERRUPTED, State.RECONCILING, State.INDETERMINATE),
}
_PRUNABLE = {State.FAILED, State.SUCCEEDED, State.CANCELLED, State.TIMED_OUT}


def _submit(path: Path, state: State) -> Job:
    """Commit a new distinct job at the requested interruption boundary.

    Returns
    -------
    Job
        The identity selected by the subsequent commands.
    """
    with ledger(path) as store:
        req = dc.replace(REQUEST, key=Digest.of(state.value.encode()))
        reply = submission.submit(store, req, MANAGER, MANAGER)
        assert isinstance(reply, Receipt), "Missing job"
        assert reply.created, "Replayed a different scenario"
        for target in _PATHS[state]:
            jobs.advance(store, reply.job.job, target)
        if state is State.RECONCILING:
            # Exercise interrupted recovery after a verified worker failure.
            stop = Stop("exit-code", "7", "c" * 32)
            with store.transaction():
                store.save_worker(Worker(Attempt(reply.job.job), "d" * 32, stop))
        return reply.job


_QUALIFIED = {
    "get",
    "list",
    "preview",
    "pruned",
    "JOB_NOT_FOUND",
    "JOB_RETAINED",
    "WAIT_TIMEOUT",
    "JOB_TIMED_OUT",
    "JOB_CANCELLED",
    "JOB_FAILED",
    "succeeded",
    "cancelled",
    "CANCELLATION_UNCONFIRMED",
    "JOB_BUSY",
    "RESUME_CONFLICT",
    "RECONCILIATION_REQUIRED",
    "failed",
    "JOB_INSPECTION_UNAVAILABLE",
    "JOB_ORPHAN",
    "indeterminate",
}
_WAIT = {
    State.SUCCEEDED: 0,
    State.TIMED_OUT: 9,
    State.CANCELLED: 7,
    State.FAILED: 7,
    State.QUEUED: 9,
}


def _outcome(code: int, *args: str) -> str:
    """Read the actual diagnostic or returned state from a checked command.

    Returns
    -------
    str
        The public outcome class reached, for example WAIT_TIMEOUT.
    """
    response = _call(code, "jobs", *args)
    if code:
        return response["error"]["code"]
    return response["result"]["state"]


def _read_only(path: Path, job: Job, state: State, actions: list[str]) -> set[str]:
    """Exercise observation, preview and refused writes against a snapshot.

    Returns
    -------
    set[str]
        Reached read and refusal outcomes.
    """
    name = _name(job)
    before = snapshot(path)
    reached = set()
    for action in actions:
        match action:
            case "get":
                assert _outcome(0, "get", name) == state.value, "Stale state"
            case "list":
                listed = _call(0, "jobs", "list")
                assert name in listed["result"]["items"], "Lost identity"
            case _:
                preview = _call(0, "jobs", "resume", name, "--dry-run")
                assert preview["result"]["dry_run"], "Recovery executed"
        reached.add(action)
    if state not in _PRUNABLE:
        reached.add(_outcome(6, "prune", "--job", name))
    if state in _WAIT:
        reached.add(_outcome(_WAIT[state], "get", name, "--wait-timeout", "1ms"))
    assert snapshot(path) == before, "Read or refusal altered history"
    return reached


def _prune(path: Path, name: str, state: State) -> set[str]:
    """Require a positive inspection before allowing explicit retention.

    Returns
    -------
    set[str]
        Refused inspections and the confirmed deletion outcome.
    """
    args = ("prune", "--job", name)
    reached = set()
    if state is State.CANCELLED:
        before = snapshot(path)
        foreign = Observation("loaded", "active", "success", "b" * 32)
        for seen, code in ((foreign, 6), (None, 10)):
            with mock.patch.object(UserServices, "inspect", return_value=seen):
                reached.add(_outcome(code, *args))
            assert snapshot(path) == before, "Unsafe prune changed history"
    result = _call(0, "jobs", *args)
    assert result["result"]["pruned"], "No tombstone"
    reached.update({"pruned", _outcome(4, "get", name)})
    return reached


def _resume(path: Path, job: Job, state: State) -> set[str]:
    """Reconcile the job or prove a conflict leaves its state untouched.

    Returns
    -------
    set[str]
        Actual recovery status and conflict diagnostics.
    """
    name = _name(job)
    reached = set()
    if state is State.INTERRUPTED:
        before = snapshot(path)
        with EnvironmentLocks(path).hold(job.environment, 0):
            reached.add(_outcome(5, "resume", name, "--timeout", "1ms"))
        assert snapshot(path) == before, "Busy lock admitted recovery"
    code = 0 if state is State.RECONCILING else 10
    reached.add(_outcome(code, "resume", name, "--idempotency-key", state.value))
    with read_ledger(path) as reader:
        actual = jobs.recover(reader, job.job).state
        expected = State.FAILED if code == 0 else State.INDETERMINATE
        assert actual is expected, "Wrong recovery terminal state"
    reached.add(actual.value)
    return reached


def _mutate(path: Path, job: Job, state: State) -> set[str]:
    """Drive a state-appropriate mutation and validate its durable outcome.

    Returns
    -------
    set[str]
        The observed command result classes.
    """
    name = _name(job)
    if state in _PRUNABLE:
        return _prune(path, name, state)
    if state not in {State.QUEUED, State.RUNNING}:
        return _resume(path, job, state)
    code = 0 if state is State.QUEUED else 10
    outcome = _outcome(code, "cancel", name)
    with read_ledger(path) as reader:
        expected = State.CANCELLED if code == 0 else State.RUNNING
        assert jobs.recover(reader, job.job).state is expected, "Lost cancellation"
    return {outcome}


_READS = ("get", "list", "preview")


# Each pytest case exercises complete histories. Fixing the first read covers
# every starting operation while leaving the other reads and state order free.
@pytest.mark.parametrize("first", _READS)
@settings(max_examples=2, deadline=None)
@given(
    states=st.permutations(tuple(State)),
    order=st.permutations((0, 1)),
)
def test_generated_controls(first: str, states: list[State], order: list[int]) -> None:
    """Require each generated history to reach every state and outcome category."""
    remaining = [action for action in _READS if action != first]
    actions = [first, *(remaining[index] for index in order)]
    absent = Observation("not-found", "inactive", "success", "")
    with (
        tempfile.TemporaryDirectory() as root,
        mock.patch.object(UserServices, "inspect", return_value=absent),
        mock.patch.dict(os.environ, {"XDG_STATE_HOME": root, "XDG_CONFIG_HOME": root}),
    ):
        os.environ.pop("KHUFU_PROFILE", None)
        (Path(root) / "cluster").write_bytes(os.urandom(16))
        path = Path(root) / "khufu"
        with ledger(path) as store:
            seed(store)
        outcomes = set()
        visited = {}
        for state in states:
            job = _submit(path, state)
            outcomes.update(_read_only(path, job, state, actions))
            outcomes.update(_mutate(path, job, state))
            visited[state] = job
        assert set(visited) == set(State), "Skipped a state"
        before = snapshot(path)
        other = _name(visited[State.RECONCILING])
        outcomes.add(
            _outcome(5, "resume", other, "--idempotency-key", State.INTERRUPTED.value)
        )
        assert snapshot(path) == before, "Recovery key conflict changed history"
        assert outcomes == _QUALIFIED, "Skipped an outcome"


@settings(max_examples=6, deadline=None)
@given(commands=st.permutations(("get", "resume", "cancel", "list", "cancel")))
def test_evolving_job(commands: list[str]) -> None:
    """Mix controls on one job and verify every persisted prefix after reopening."""
    absent = Observation("not-found", "inactive", "success", "")
    with (
        tempfile.TemporaryDirectory() as root,
        mock.patch.object(UserServices, "inspect", return_value=absent),
        mock.patch.dict(os.environ, {"XDG_STATE_HOME": root, "XDG_CONFIG_HOME": root}),
    ):
        os.environ.pop("KHUFU_PROFILE", None)
        path = Path(root) / "khufu"
        (path.parent / "cluster").write_bytes(os.urandom(16))
        with ledger(path) as store:
            seed(store)
        job = _submit(path, State.QUEUED)
        name = _name(job)
        expected = State.QUEUED
        for action in commands:
            before = snapshot(path)
            previous = expected
            if action == "cancel":
                expected = State.CANCELLED
            if action == "list":
                items = _call(0, "jobs", action)["result"]["items"]
                assert items == [name], "Wrong visible job"
            else:
                assert _outcome(0, action, name) == expected.value, "Stale response"
            if previous == expected:
                assert snapshot(path) == before, "Unchanged job gained history"
            with read_ledger(path) as reader:
                history = () if expected is State.QUEUED else (State.CANCELLED,)
                assert reader.history(job.job) == history, "Unexpected transition"
        assert expected is State.CANCELLED, "Skipped cancellation"
        assert "pruned" in _prune(path, name, expected), "Lost retention receipt"
