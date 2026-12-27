"""One-step reference table independent of production replay and policy helpers."""

import dataclasses as dc

from khufu.domain import jobs as j
from khufu.domain.jobs import Phase, Result, State

_EDGES = {
    State.QUEUED: {State.CANCELLED, State.RUNNING, State.INTERRUPTED},
    State.RUNNING: {
        State.CANCELLED,
        State.FAILED,
        State.SUCCEEDED,
        State.TIMED_OUT,
        State.INTERRUPTED,
    },
    State.INTERRUPTED: {State.RECONCILING},
    State.RECONCILING: {State.FAILED, State.INDETERMINATE, State.RUNNING},
}
_UNRESOLVED = {
    (
        State.RUNNING,
        Phase.INTENT_RECORDED,
        State.INTERRUPTED,
    ): Phase.NEEDS_RECONCILIATION,
    (
        State.INTERRUPTED,
        Phase.NEEDS_RECONCILIATION,
        State.RECONCILING,
    ): Phase.NEEDS_RECONCILIATION,
    (
        State.RECONCILING,
        Phase.NEEDS_RECONCILIATION,
        State.INDETERMINATE,
    ): Phase.INDETERMINATE,
}
_OBSERVATIONS = {
    (State.RUNNING, Phase.INTENT_RECORDED): {
        Result.SUCCESS: Phase.OUTCOME_RECORDED,
        Result.FAILURE: Phase.OUTCOME_RECORDED,
    },
    (State.RECONCILING, Phase.NEEDS_RECONCILIATION): {
        Result.SUCCESS: Phase.OUTCOME_RECORDED,
        Result.FAILURE: Phase.OUTCOME_RECORDED,
        Result.AMBIGUOUS: Phase.INDETERMINATE,
        Result.ABSENT: Phase.PENDING,
    },
}


def _edge(run: j.Run, target: State) -> j.Run | None:
    """Look up job moves with or without an unresolved attempt.

    Returns
    -------
    j.Run | None
        The new projection or refusal.
    """
    if run.attempts:
        last = run.attempts[-1]
        if last.phase in {Phase.INTENT_RECORDED, Phase.NEEDS_RECONCILIATION}:
            phase = _UNRESOLVED.get((run.state, last.phase, target))
            if phase is None:
                return None
            return j.Run(target, (*run.attempts[:-1], dc.replace(last, phase=phase)))
    return (
        j.Run(target, run.attempts) if target in _EDGES.get(run.state, set()) else None
    )


def _intent(run: j.Run, action: j.Intent) -> j.Run | None:
    """Require a running job, unused ID and unchanged pending declaration.

    Returns
    -------
    j.Run | None
        New attempt history or refusal.
    """
    if run.state != State.RUNNING:
        return None
    if any(row.intent.attempt == action.attempt for row in run.attempts):
        return None
    if run.attempts:
        last = run.attempts[-1]
        original = dc.replace(action, attempt=last.intent.attempt)
        if last.phase != Phase.PENDING or original != last.intent:
            return None
    return j.Run(
        State.RUNNING, (*run.attempts, j.Attempt(action, Phase.INTENT_RECORDED))
    )


def _classify(
    state: State, last: j.Attempt, action: j.Observation | j.RetryRequest
) -> Phase | None:
    """Use the step table and declaration to authorize retry and recovery.

    Returns
    -------
    Phase | None
        Next phase if this is a permitted event.
    """
    safe = last.intent.retry == j.Retry.SAFE
    if isinstance(action, j.RetryRequest):
        ready = (state, last.phase, last.outcome and last.outcome.result)
        failed = (State.RUNNING, Phase.OUTCOME_RECORDED, Result.FAILURE)
        return Phase.PENDING if safe and ready == failed else None
    phase = _OBSERVATIONS.get((state, last.phase), {}).get(action.result)
    can_replay = safe and last.intent.recovery == j.Recovery.OBSERVE
    if phase == Phase.PENDING and not can_replay:
        return Phase.INDETERMINATE
    return phase


def predict(run: j.Run, action: j.Change) -> j.Run | None:
    """Predict one event for the generated single-step histories.

    Returns
    -------
    j.Run | None
        The expected immutable successor or refusal.
    """
    match action:
        case State():
            return _edge(run, action)
        case j.Intent():
            return _intent(run, action)
    if not run.attempts:
        return None
    last = run.attempts[-1]
    if (action.step, action.attempt) != (last.intent.step, last.intent.attempt):
        return None
    phase = _classify(run.state, last, action)
    if phase is None:
        return None
    result = action if isinstance(action, j.Observation) else last.outcome
    state = State.INDETERMINATE if phase == Phase.INDETERMINATE else run.state
    return j.Run(state, (*run.attempts[:-1], j.Attempt(last.intent, phase, result)))
