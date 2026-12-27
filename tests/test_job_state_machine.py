"""Independent diagram checks for the pure transition relation."""

import dataclasses as dc
import itertools

import pytest

from khufu.domain import jobs as j
from khufu.domain.job_transitions import transition
from khufu.domain.jobs import Run, State, TransitionError
from khufu.domain.ledger import Digest
from tests.job_fixture import FIRST, STEP, observed
from tests.job_oracle import predict


@pytest.mark.parametrize("source", list(State))
def test_diagram(source: State) -> None:
    """Check all 81 combinations against Figure 3."""
    allowed = {
        "queued": {"running", "cancelled", "interrupted"},
        "running": {"succeeded", "cancelled", "timed_out", "failed", "interrupted"},
        "interrupted": {"reconciling"},
        "reconciling": {"running", "failed", "indeterminate"},
    }
    run = Run(source)
    for target in State:
        if target.value in allowed.get(source.value, set()):
            assert transition(run, target).state is target, "Legal edge rejected"
        else:
            with pytest.raises(TransitionError, match="illegal_transition"):
                transition(run, target)


@pytest.mark.parametrize("phase", list(j.Phase))
@pytest.mark.parametrize("retry", list(j.Retry))
@pytest.mark.parametrize("recovery", list(j.Recovery))
def test_attempt_table(phase: j.Phase, retry: j.Retry, recovery: j.Recovery) -> None:
    """Check the one-step relation across policy, state and identity combinations."""
    intent = dc.replace(FIRST, retry=retry, recovery=recovery)
    fresh = Digest.of(b"fresh")
    actions = (
        intent,
        dc.replace(intent, attempt=fresh),
        dc.replace(intent, attempt=fresh, inputs=fresh),
        j.RetryRequest(STEP, FIRST.attempt),
        j.RetryRequest(STEP, fresh),
        *(observed(result) for result in j.Result),
        dc.replace(observed(j.Result.SUCCESS), attempt=fresh),
    )
    outcomes = (
        (observed(j.Result.SUCCESS), observed(j.Result.FAILURE))
        if phase == j.Phase.OUTCOME_RECORDED
        else (None,)
    )
    for state, outcome, action in itertools.product(State, outcomes, actions):
        run = Run(state, (j.Attempt(intent, phase, outcome),))
        expected = predict(run, action)
        if expected is None:
            with pytest.raises(TransitionError, match="illegal_transition"):
                transition(run, action)
        else:
            assert transition(run, action) == expected, "Attempt table diverged"
