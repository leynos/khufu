"""Generate job command histories and check durable states across reopens."""

import dataclasses as dc
import os
import tempfile
from pathlib import Path
from unittest import mock

from hypothesis import given, settings
from hypothesis import strategies as st

from khufu.adapters.commands.supervision import UserServices
from khufu.adapters.ledger import ledger, read_ledger
from khufu.adapters.mutation_lock import EnvironmentLocks
from khufu.application import jobs, submission
from khufu.domain.jobs import State
from khufu.domain.ledger import Digest, Job
from khufu.domain.submission import Receipt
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
        return reply.job


def _read_only(path: Path, job: Job, state: State, actions: list[str]) -> None:
    """Exercise observation, preview and refused writes against a snapshot."""
    name = _name(job)
    before = snapshot(path)
    for action in actions:
        match action:
            case "get":
                response = _call(0, "jobs", "get", name)
                assert response["result"]["state"] == state.value, "Stale state"
            case "list":
                listed = _call(0, "jobs", "list")
                assert name in listed["result"]["items"], "Lost identity"
            case _:
                _call(0, "jobs", "resume", name, "--dry-run")
    if state not in _PRUNABLE:
        _call(6, "jobs", "prune", "--job", name)
    assert snapshot(path) == before, "Read or refusal altered history"


def _mutate(path: Path, job: Job, state: State) -> str:
    """Drive one control transition and independently inspect its outcome.

    Returns
    -------
    str
        The exercised command outcome class.
    """
    name = _name(job)
    if state in _PRUNABLE:
        _call(0, "jobs", "prune", "--job", name)
        _call(4, "jobs", "get", name)
        return "pruned"
    if state is State.QUEUED:
        _call(9, "jobs", "get", name, "--wait-timeout", "1ms")
        _call(0, "jobs", "cancel", name)
        expected = State.CANCELLED
    elif state is State.RUNNING:
        _call(10, "jobs", "cancel", name)
        expected = State.RUNNING
    else:
        _call(10, "jobs", "resume", name)
        expected = State.INDETERMINATE
    with read_ledger(path) as reader:
        assert jobs.recover(reader, job.job).state is expected, "Wrong durable result"
    return expected.value


@settings(max_examples=4, deadline=None)
@given(
    states=st.permutations(tuple(State)),
    actions=st.permutations(("get", "list", "preview")),
)
def test_generated_controls(states: list[State], actions: list[str]) -> None:
    """Require each generated history to reach every state and outcome category."""
    with (
        tempfile.TemporaryDirectory() as root,
        mock.patch.object(UserServices, "inspect", return_value=None),
        mock.patch.dict(os.environ, {"XDG_STATE_HOME": root, "XDG_CONFIG_HOME": root}),
    ):
        os.environ.pop("KHUFU_PROFILE", None)
        path = Path(root) / "khufu"
        with ledger(path) as store:
            seed(store)
        outcomes = set()
        visited = set()
        for state in states:
            job = _submit(path, state)
            _read_only(path, job, state, actions)
            if state is State.INTERRUPTED:
                before = snapshot(path)
                with EnvironmentLocks(path).hold(job.environment, 0):
                    _call(5, "jobs", "resume", _name(job), "--timeout", "1ms")
                assert snapshot(path) == before, "Busy lock admitted recovery"
                outcomes.add("busy")
            outcomes.add(_mutate(path, job, state))
            visited.add(state)
        assert visited == set(State), "Skipped a state"
        assert outcomes == {
            "busy",
            "pruned",
            "cancelled",
            "running",
            "indeterminate",
        }, "Skipped an outcome"
