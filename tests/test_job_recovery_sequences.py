"""Generate interrupted job histories and check durable recovery after each prefix."""

import dataclasses as dc
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import mock

import hypothesis as hyp
import pytest
from hypothesis import strategies as st

from khufu.adapters.ledger import ledger
from khufu.application.job_controls import Observers
from khufu.application.jobs import advance, recover
from khufu.application.lifecycle import resume
from khufu.domain.jobs import Intent, Observation, Phase, Result, RetryRequest, State
from khufu.domain.ledger import Digest, Job
from tests.job_fixture import FIRST, JOB, enqueue_supervised, observed


def _interrupt(path: Path, retries: int) -> tuple[Job, Intent, list[Observation]]:
    """Exercise failed attempts before interrupting the latest one.

    Returns
    -------
    tuple[Job, Intent, list[Observation]]
        The submitted job, pending intent and earlier definitive failures.
    """
    with ledger(path) as store:
        enqueue_supervised(store)
        job = store.lookup(Job, JOB)
        assert job is not None, "Missing submitted job"
        advance(store, JOB, State.RUNNING)
        advance(store, JOB, FIRST)
    intent = FIRST
    prior: list[Observation] = []
    for number in range(retries):
        with ledger(path) as store:
            failed = dc.replace(observed(Result.FAILURE), attempt=intent.attempt)
            advance(store, JOB, failed)
            prior.append(failed)
            advance(store, JOB, RetryRequest(intent.step, intent.attempt))
            intent = dc.replace(FIRST, attempt=Digest.of(bytes([number])))
            advance(store, JOB, intent)
    with ledger(path) as store:
        advance(store, JOB, State.INTERRUPTED)
    return job, intent, prior


@pytest.mark.parametrize("result", [Result.SUCCESS, Result.FAILURE])
@hyp.settings(max_examples=6, deadline=None)
@hyp.given(
    retries=st.integers(min_value=0, max_value=2),
    actions=st.permutations(("read", "resume", "resume")),
)
def test_recovery_sequence(result: Result, retries: int, actions: list[str]) -> None:
    """Recover the last attempt only and reject replay after a fresh open."""
    with TemporaryDirectory() as root:
        path = Path(root)
        job, intent, prior = _interrupt(path, retries)
        evidence = dc.replace(observed(result), attempt=intent.attempt)
        observer = mock.Mock(return_value=evidence)
        expected = State.INTERRUPTED
        for action in actions:
            if action == "resume":
                expected = (
                    State.FAILED if result is Result.FAILURE else State.INDETERMINATE
                )
                with ledger(path) as store:
                    actual = resume(store, job, observers=Observers(observe=observer))
                    assert actual is expected, "Unexpected recovery status"
            with ledger(path) as store:
                run = recover(store, JOB)
                assert run.state is expected, "Lost transition on reopen"
                latest = None if expected is State.INTERRUPTED else evidence
                assert [a.outcome for a in run.attempts] == [*prior, latest], (
                    "Lost or duplicated evidence"
                )
        observer.assert_called_once_with(intent)


def test_resume_absent_effect(tmp_path: Path) -> None:
    """Retain absence for a safe retry without dispatching another attempt."""
    job, intent, _ = _interrupt(tmp_path, 0)
    absent = observed(Result.ABSENT)
    observer = mock.Mock(return_value=absent)
    for _ in range(2):
        with ledger(tmp_path) as store:
            state = resume(store, job, observers=Observers(observe=observer))
            assert state is State.INDETERMINATE, "Absence settled the job"
        with ledger(tmp_path) as store:
            run = recover(store, JOB)
            assert run.state is state, "Lost recovery decision"
            (attempt,) = run.attempts
            assert attempt.intent == intent, "Replayed the effect"
            assert attempt.outcome == absent, "Lost absence evidence"
            assert attempt.phase is Phase.PENDING, "Lost safe retry eligibility"
            assert store.worker(JOB) is None, "Dispatched a worker"
    observer.assert_called_once_with(intent)
