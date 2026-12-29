"""Coordinate execution and observation against existing durable job history.

Only the verified worker holds the mutation lock. It rechecks its identity
after waiting and keeps the lock throughout the effect.
"""

import contextlib
import dataclasses as dc
import typing as typ

from khufu.application import image_diagnostics, readiness
from khufu.application.job_observation import SYSTEM_CLOCK, Clock, Reading, poll
from khufu.application.jobs import record_change, recover
from khufu.domain.job_transitions import transition
from khufu.domain.jobs import (
    Effect,
    Phase,
    State,
    TransitionError,
    interrupted_outcome,
    pending_archive,
)
from khufu.domain.ledger import Job
from khufu.domain.submission import Mode
from khufu.domain.supervision import Outcome, valid_invocation

if typ.TYPE_CHECKING:
    import collections.abc as cabc

    from khufu.domain import jobs, supervision
    from khufu.domain.image_receipts import ImageReceipt
    from khufu.domain.ledger import Digest
    from khufu.domain.supervision import Worker
    from khufu.ports.diagnostics import DiagnosticSink
    from khufu.ports.ledger import LedgerReader
    from khufu.ports.mutation_lock import MutationLocks
    from khufu.ports.supervision import ControlStore


def observe(
    store: LedgerReader,
    job: Digest,
    *,
    wait: float | None = None,
    clock: Clock = SYSTEM_CLOCK,
) -> State | None:
    """Observe without changing the job, for example observe(store, job, wait=2).

    Returns
    -------
    State | None
        Current state for plain reads, or a settled state on a timed wait.
        None indicates only expiration of the observer's deadline.

    Raises (from poll)
    ------------------
    ValueError
        If the caller supplies an invalid observation period.
    """
    current = poll(lambda: Reading(recover(store, job).state), wait, clock)
    return current.state if current else None


def _running_job(store: ControlStore, identity: Digest) -> Job:
    """Load an authorized job inside the mutation transaction.

    Returns
    -------
    Job
        The current job, for example _running_job(store, owner.attempt.job).

    Raises
    ------
    TransitionError
        If the job disappeared or left the running state.
    """
    job = store.lookup(Job, identity)
    if job is None or recover(store, identity).state is not State.RUNNING:
        raise TransitionError
    return job


def is_supervised(store: ControlStore, job: Digest) -> bool:
    """Check the persisted mode before supervised observation or mutation.

    Returns
    -------
    bool
        False for legacy records even if a worker receipt survives.
    """
    return store.execution_mode(job) is Mode.SUPERVISED


def require_claim(store: ControlStore, owner: Worker) -> Job:
    """Check a durable attempt within the reserved writer transaction.

    Returns
    -------
    Job
        Persisted job including the authenticated environment.

    Raises
    ------
    TransitionError
        If a stale or unverified caller tries to run an effect.
    """
    identity = owner.attempt.job
    if any((owner.stop, owner.denied)):
        raise TransitionError
    if not valid_invocation(owner.invocation) or store.worker(identity) != owner:
        raise TransitionError
    if store.control(identity) is not None:
        raise TransitionError
    return _running_job(store, identity)


def verified_job(store: ControlStore, owner: Worker) -> Job:
    """Check the durable attempt, for example verified_job(store, worker).

    Returns
    -------
    Job
        The authorized job before or after taking the mutation lock.

    Raises
    ------
    TransitionError
        If the worker lacks a supervised execution record.
    """
    with store.transaction():
        job = require_claim(store, owner)
        if not is_supervised(store, job.job):
            raise TransitionError
        return job


@contextlib.contextmanager
def mutation(
    store: ControlStore,
    locks: MutationLocks,
    owner: Worker,
    *,
    timeout: float,
) -> cabc.Generator[Job]:
    """Protect an effect window, for example mutation(db, locks, owner, timeout=1).

    Yields
    ------
    Job
        The verified job while the worker holds its exclusive lock.

    Raises
    ------
    TransitionError
        If the job changed while waiting for the lock.
    """
    job = verified_job(store, owner)
    with locks.hold(job.environment, timeout):
        if verified_job(store, owner) != job:
            raise TransitionError
        yield job


@dc.dataclass(frozen=True, slots=True)
class Observers:
    """Bind service and optional typed effect checks at the composition root."""

    inspect: (
        cabc.Callable[[supervision.Attempt], supervision.Observation | None] | None
    ) = None
    observe: cabc.Callable[[jobs.Intent], jobs.Observation | None] | None = None
    image: cabc.Callable[[ImageReceipt], ImageReceipt | None] | None = None
    sink: DiagnosticSink | None = None

    def gone(self, owner: Worker) -> bool:
        """Check for verified loss outside the writer transaction.

        Returns
        -------
        bool
            Whether this service can no longer run effects.
        """
        if owner.stop or owner.denied:
            return settled(owner)
        seen = self.inspect(owner.attempt) if self.inspect else None
        return owner.confirmed_loss(seen)

    def effect(self, intent: jobs.Intent) -> jobs.Observation | None:
        """Check the observation against the exact pending attempt.

        Returns
        -------
        jobs.Observation | None
            Typed evidence, if this operation has an available observer.

        Raises
        ------
        TransitionError
            When an observer returns another attempt's evidence.
        """
        change = self.observe(intent) if self.observe else None
        if change is None:
            return None
        if (change.step, change.attempt) != (intent.step, intent.attempt):
            raise TransitionError
        return change


def settled(owner: Worker) -> bool:
    """Check durable terminal evidence, for example settled(claimed).

    Returns
    -------
    bool
        True for explicit denial or a stop with a verified invocation.
    """
    return owner.denied or (
        owner.stop is not None and valid_invocation(owner.invocation)
    )


def reconcile(
    store: ControlStore,
    job: Digest,
    owner: Worker | None,
    observers: Observers,
) -> State:
    """Observe uncertain attempts, for example reconcile(db, job, owner, checks).

    Returns
    -------
    State
        The persisted result. A missing observer leaves the effect uncertain.
    """
    run = recover(store, job)
    if pending_archive(run):
        return run.state
    changes, held, pending = _observations(store, job, run, observers)
    with store.transaction():
        current = recover(store, job)
        if current != run or store.worker(job) != owner:
            return current.state
        state = _settle(store, job, owner, _record_outcomes(store, job, run, changes))
    if held and state is State.INDETERMINATE:
        readiness.report_hold(observers.sink)
    image_diagnostics.recovered(observers.sink, owner, state, pending=pending)
    return state


type _Evidence = tuple[jobs.Observation, ImageReceipt | None]


def _observations(
    store: ControlStore, job: Digest, run: jobs.Run, observers: Observers
) -> tuple[list[_Evidence], bool, bool]:
    """Collect typed observations without holding a SQLite writer reservation.

    Returns
    -------
    tuple[list[_Evidence], bool, bool]
        Ordered evidence, a creation hold and an unresolved image flag.
    """
    changes: list[_Evidence] = []
    held = False
    pending = False
    for attempt in run.attempts:
        if attempt.phase is not Phase.NEEDS_RECONCILIATION:
            continue
        intent = attempt.intent
        if readiness.requires_readiness(job, intent):
            held = True
            continue
        prior = _pending_image(store, job, intent)
        # Discard receipts committed after the history read.
        if prior is not None and _history_changed(store, job, run):
            return [], False, False
        if evidence := _evidence(observers, intent, prior):
            changes.append(evidence)
        elif prior is not None:
            pending = True
    return changes, held, pending


def _history_changed(store: ControlStore, job: Digest, run: jobs.Run) -> bool:
    """Check that the receipt read belongs to the observed history.

    Returns
    -------
    bool
        True when another writer changed the run during observation.
    """
    return recover(store, job) != run


def _pending_image(
    store: ControlStore, job: Digest, intent: jobs.Intent
) -> ImageReceipt | None:
    """Distinguish image reservations from legacy builds and unrelated effects.

    Returns
    -------
    ImageReceipt | None
        The coherent receipt for this attempt when one exists.
    """
    if intent.effect is not Effect.BUILD:
        return None
    return store.image_receipt(job, intent.step, intent.attempt)


def _evidence(
    observers: Observers, intent: jobs.Intent, prior: ImageReceipt | None
) -> _Evidence | None:
    """Derive image outcomes from receipts because a digest cannot recover an ID.

    Returns
    -------
    _Evidence | None
        One verified pair or no authoritative observation.

    """
    if prior is None:
        change = observers.effect(intent)
        return (change, None) if change else None
    result = observers.image(prior) if observers.image else None
    if result is None:
        return None
    return _confirmed(intent, prior, result)


def _confirmed(
    intent: jobs.Intent, prior: ImageReceipt, result: ImageReceipt
) -> _Evidence:
    """Bind the recovered identity to the original immutable reservation.

    Returns
    -------
    _Evidence
        A terminal receipt and its corresponding history event.

    Raises
    ------
    TransitionError
        If the image observer substitutes another build or a nonterminal phase.
    """
    outcome = result.observation(intent.step)
    if not outcome or not result.follows(prior):
        raise TransitionError
    return outcome, result


def _record_outcomes(
    store: ControlStore, job: Digest, run: jobs.Run, changes: list[_Evidence]
) -> jobs.Run:
    """Stop recording evidence at the first terminal transition.

    Returns
    -------
    jobs.Run
        The projection after the accepted observations.
    """
    for change, receipt in changes:
        run = record_change(store, job, run, change)
        if receipt is not None:
            store.save_image(job, change.step, receipt)
        if run.state is State.INDETERMINATE:
            break
    return run


def _settle(
    store: ControlStore, job: Digest, owner: Worker | None, run: jobs.Run
) -> State:
    """Record the final decision in the same reservation as the evidence.

    Returns
    -------
    State
        The outcome obtained from the transition relation.
    """
    if run.state is State.INDETERMINATE:
        return run.state
    stop = owner.stop if owner else None
    result = Outcome(stop.result) if stop and stop.result else None
    failed = result in {
        Outcome.SIGNAL,
        Outcome.EXIT_CODE,
        Outcome.TIMEOUT,
    }
    outcome = interrupted_outcome(run, worker_failed=failed)
    target = transition(run, outcome).state
    store.record(job, target, None)
    return target
