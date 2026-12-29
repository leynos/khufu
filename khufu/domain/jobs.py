"""Pure job and step-attempt transitions for live execution and replay."""

import dataclasses as dc
import enum

from khufu.domain.ledger import Digest, Event, EventKind


class State(enum.StrEnum):
    """Job states from Figure 3."""

    QUEUED = "queued"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    CANCELLED = "cancelled"
    TIMED_OUT = "timed_out"
    INTERRUPTED = "interrupted"
    RECONCILING = "reconciling"
    INDETERMINATE = "indeterminate"


class Effect(enum.IntEnum):
    """Class of external action declared by the executor."""

    BUILD = 1
    DEPLOY = 2
    MIGRATE = 3
    CHECK = 4
    CLEANUP = 5


class Retry(enum.IntEnum):
    """Whether an observed failure may be retried."""

    NEVER = 1
    SAFE = 2


class Recovery(enum.IntEnum):
    """Policy after losing an effect response."""

    OBSERVE = 1
    NO_REPLAY = 2


class Result(enum.IntEnum):
    """Definitive results and recovery-only observations."""

    SUCCESS = 1
    FAILURE = 2
    ABSENT = 3
    AMBIGUOUS = 4


class Phase(enum.StrEnum):
    """Step states including the uncertain effect boundary."""

    PENDING = "pending"
    INTENT_RECORDED = "intent_recorded"
    OUTCOME_RECORDED = "outcome_recorded"
    NEEDS_RECONCILIATION = "needs_reconciliation"
    INDETERMINATE = "indeterminate"


class TransitionError(ValueError):
    """Reject an illegal transition without including its inputs."""

    reason = "illegal_transition"

    def __init__(self) -> None:
        """Expose a stable machine reason."""
        super().__init__(self.reason)


@dc.dataclass(frozen=True, slots=True)
class Intent:
    """Immutable attempt identity and declared effect policy."""

    step: Digest
    attempt: Digest
    effect: Effect
    inputs: Digest
    observer: Digest
    retry: Retry
    recovery: Recovery

    def __post_init__(self) -> None:
        """Reject missing or cross-typed policies before accepting intent.

        Raises
        ------
        TransitionError
            On malformed attempt declarations.
        """
        references = (self.step, self.attempt, self.inputs, self.observer)
        policies = (type(self.effect), type(self.retry), type(self.recovery))
        if policies != (Effect, Retry, Recovery) or not all(
            isinstance(item, Digest) for item in references
        ):
            raise TransitionError


@dc.dataclass(frozen=True, slots=True)
class Observation:
    """An observed effect and redacted evidence reference."""

    step: Digest
    attempt: Digest
    result: Result
    evidence: Digest

    def __post_init__(self) -> None:
        """Require a classified observation with an evidence reference.

        Raises
        ------
        TransitionError
            On untyped observations.
        """
        if not isinstance(self.result, Result) or not isinstance(self.evidence, Digest):
            raise TransitionError


@dc.dataclass(frozen=True, slots=True)
class RetryRequest:
    """Explicitly permit a new attempt after a failed observation."""

    step: Digest
    attempt: Digest


type Change = State | Intent | Observation | RetryRequest


@dc.dataclass(frozen=True, slots=True)
class Attempt:
    """One historical attempt, retained even after a retry."""

    intent: Intent
    phase: Phase = Phase.INTENT_RECORDED
    outcome: Observation | None = None

    def permits(self, candidate: Intent) -> bool:
        """Check replacement policy, for example attempt.permits(new_intent).

        Returns
        -------
        bool
            Whether only the attempt identity changes after retry approval.
        """
        expected = dc.replace(self.intent, attempt=candidate.attempt)
        return self.phase is Phase.PENDING and candidate == expected


@dc.dataclass(frozen=True, slots=True)
class Run:
    """Derived immutable state of a single job."""

    state: State = State.QUEUED
    attempts: tuple[Attempt, ...] = ()

    def latest(self, step: Digest) -> Attempt | None:
        """Return the last attempt for a step, for example run.latest(step).

        Returns
        -------
        Attempt | None
            The current attempt, if the step has ever started.
        """
        return next((a for a in reversed(self.attempts) if a.intent.step == step), None)


def effect_event(job: Digest, change: Intent | Observation) -> Event:
    """Bind the effect to its attempt, for example effect_event(job, intent).

    Returns
    -------
    Event
        The existing ledger fingerprint over three fixed-width identities
        followed by one byte identifying intent or observed outcome.
    """
    kind = EventKind.INTENT if isinstance(change, Intent) else EventKind.OUTCOME
    identity = job.value + change.step.value + change.attempt.value + bytes([kind])
    return Event(Digest.of(identity), change.step, kind)


def archive_attempt(step: Digest) -> Digest:
    """Identify a cleanup reserved for supervised local file removal.

    Returns
    -------
    Digest
        For example, an archive intent for this step always has this attempt.
    """
    return Digest.of(b"cleanup" + step.value)


def pending_archive(run: Run) -> bool:
    """Keep local removal outside generic read-only effect observation.

    Returns
    -------
    bool
        True for example after an interrupted export before its unlink.
    """
    return any(
        item.phase is Phase.NEEDS_RECONCILIATION
        and item.intent.effect is Effect.CLEANUP
        and item.intent.attempt == archive_attempt(item.intent.step)
        for item in run.attempts
    )


def _failed(run: Run) -> bool:
    """Check only the latest outcome of each step, excluding superseded failures.

    Returns
    -------
    bool
        Whether a current step failed definitively.
    """
    latest = {item.intent.step: item.outcome for item in run.attempts}
    return any(item and item.result is Result.FAILURE for item in latest.values())


def interrupted_outcome(run: Run, stop_result: str | None) -> State:
    """Choose a safe terminal result when no executor can continue the job.

    Returns
    -------
    State
        For example, an unresolved attempt stays indeterminate even when
        a timeout ended the worker.
    """
    if any(item.phase is Phase.NEEDS_RECONCILIATION for item in run.attempts):
        return State.INDETERMINATE
    if stop_result in {"signal", "exit-code", "timeout"}:
        return State.FAILED
    return State.FAILED if _failed(run) else State.INDETERMINATE
