"""Pure transition relation shared by durable replay and acceptance."""

import dataclasses as dc
import functools
import typing as typ

from khufu.domain.jobs import (
    Attempt,
    Change,
    Intent,
    Observation,
    Phase,
    Recovery,
    Result,
    Retry,
    Run,
    State,
    TransitionError,
)

if typ.TYPE_CHECKING:
    import collections.abc as cabc

_EDGES = {
    State.QUEUED: {State.RUNNING, State.CANCELLED, State.INTERRUPTED},
    State.RUNNING: {
        State.SUCCEEDED,
        State.FAILED,
        State.CANCELLED,
        State.TIMED_OUT,
        State.INTERRUPTED,
    },
    State.INTERRUPTED: {State.RECONCILING},
    State.RECONCILING: {State.RUNNING, State.FAILED, State.INDETERMINATE},
}


def _move(run: Run, target: State) -> Run:
    """Apply one job edge without discarding in-flight intent.

    Returns
    -------
    Run
        The successor with uncertainty explicitly marked.

    Raises
    ------
    TransitionError
        For an illegal edge or unresolved attempt.
    """
    if target not in _EDGES.get(run.state, set()):
        raise TransitionError
    open_phases = {Phase.INTENT_RECORDED, Phase.NEEDS_RECONCILIATION}
    if not any(a.phase in open_phases for a in run.attempts):
        return dc.replace(run, state=target)
    if target not in {State.INTERRUPTED, State.RECONCILING, State.INDETERMINATE}:
        raise TransitionError
    phase = (
        Phase.INDETERMINATE
        if target is State.INDETERMINATE
        else Phase.NEEDS_RECONCILIATION
    )
    attempts = tuple(
        dc.replace(a, phase=phase) if a.phase in open_phases else a
        for a in run.attempts
    )
    return Run(target, attempts)


def _start(run: Run, intent: Intent) -> Run:
    """Accept only a new attempt under its original declaration.

    Returns
    -------
    Run
        Job with the next durable intent.

    Raises
    ------
    TransitionError
        On replay or policy substitution.
    """
    used = {a.intent.attempt for a in run.attempts}
    if run.state is not State.RUNNING or intent.attempt in used:
        raise TransitionError
    prior = run.latest(intent.step)
    if prior is not None and not prior.permits(intent):
        raise TransitionError
    return Run(run.state, (*run.attempts, Attempt(intent)))


def _observe(run: Run, prior: Attempt, change: Observation) -> Attempt:
    """Classify confirmed and uncertain effects conservatively.

    Returns
    -------
    Attempt
        The next attempt projection, including the observation.

    Raises
    ------
    TransitionError
        When a result is out of context.
    """
    before = (run.state, prior.phase)
    normal = (State.RUNNING, Phase.INTENT_RECORDED)
    recovering = (State.RECONCILING, Phase.NEEDS_RECONCILIATION)
    if before not in {normal, recovering}:
        raise TransitionError
    if change.result in {Result.SUCCESS, Result.FAILURE}:
        return Attempt(prior.intent, Phase.OUTCOME_RECORDED, change)
    if before != recovering:
        raise TransitionError
    replay = (prior.intent.retry, prior.intent.recovery, change.result)
    safe = replay == (Retry.SAFE, Recovery.OBSERVE, Result.ABSENT)
    return Attempt(prior.intent, Phase.PENDING if safe else Phase.INDETERMINATE, change)


def _retry(run: Run, prior: Attempt) -> Attempt:
    """Authorize a fresh identity only after a retryable failure.

    Returns
    -------
    Attempt
        The step can accept a new attempt.

    Raises
    ------
    TransitionError
        If the observation or policy does not permit replay.
    """
    if not prior.outcome:
        raise TransitionError
    classification = (run.state, prior.phase, prior.outcome.result, prior.intent.retry)
    if classification != (
        State.RUNNING,
        Phase.OUTCOME_RECORDED,
        Result.FAILURE,
        Retry.SAFE,
    ):
        raise TransitionError
    return dc.replace(prior, phase=Phase.PENDING)


def transition(run: Run, change: Change) -> Run:
    """Advance the aggregate, for example transition(Run(), State.RUNNING).

    Returns
    -------
    Run
        New state without modifying the input.

    Raises
    ------
    TransitionError
        For an event that does not match the current attempt.
    """
    match change:
        case State():
            return _move(run, change)
        case Intent():
            return _start(run, change)
    prior = run.latest(change.step)
    if prior is None or change.attempt != prior.intent.attempt:
        raise TransitionError
    current = (
        _observe(run, prior, change)
        if isinstance(change, Observation)
        else _retry(run, prior)
    )
    attempts = tuple(current if a is prior else a for a in run.attempts)
    updated = Run(run.state, attempts)
    if current.phase is Phase.INDETERMINATE:
        return _move(updated, State.INDETERMINATE)
    return updated


def replay(changes: cabc.Iterable[Change]) -> Run:
    """Fold ordered changes into one run, for example replay((State.RUNNING,)).

    Returns
    -------
    Run
        The state after the last change, or a queued run without changes.

    Notes
    -----
    TransitionError propagates from the first illegal change.
    """
    return functools.reduce(transition, changes, Run())
