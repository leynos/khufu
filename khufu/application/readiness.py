"""Verify the complete creation lineage on completion, retention and readback."""

import typing as typ

from khufu.application import jobs as history
from khufu.application.diagnostics import Event
from khufu.application.publication import publish_diagnostic
from khufu.domain import bootstrap, jobs
from khufu.domain import ledger as m
from khufu.domain import submission as policy
from khufu.domain.submission import Request

if typ.TYPE_CHECKING:
    from khufu.domain.environment import Creation
    from khufu.ports.diagnostics import DiagnosticSink
    from khufu.ports.supervision import RetentionStore


def request(creation: Creation, key: m.Digest) -> Request:
    """Bind the environment separately from its platform and configuration.

    Returns
    -------
    Request
        For example, submit the result with matching expected and observed managers.
    """
    environment = m.Digest.of(creation.environment_id.encode("ascii"))
    plan = m.Plan(m.Digest.of(creation.encoding), environment)
    return Request(plan, ("environment", "create"), key)


def registered(store: RetentionStore, job: m.Job) -> tuple[Creation, m.Digest]:
    """Cross-check the request against the job's original forward mapping.

    Returns
    -------
    tuple[Creation, m.Digest]
        Inputs for replay or further claim checks.

    Raises
    ------
    LedgerReferenceError
        If either the scoped mapping or mode is missing or stale.
    """
    creation, key = store.creation_request(job)
    expected = request(creation, key)
    if store.execution_mode(
        job.job
    ) is not policy.Mode.SUPERVISED or store.find_submission(expected) != (
        job,
        expected.plan,
    ):
        msg = "unbound creation job"
        raise m.LedgerReferenceError(msg)
    return creation, key


_OBSERVER = m.Digest.of(b"environment.create.kind.exit.v1")


def _step(job: m.Digest) -> m.Digest:
    """Derive the reserved step independently of the stored request.

    Returns
    -------
    m.Digest
        The same step for every attempt to create the job's environment.
    """
    return m.Digest.of(b"environment.create" + job.value)


def requires_readiness(job: m.Digest, pending: jobs.Intent) -> bool:
    """Reserve either creation marker even if the other has been lost.

    Returns
    -------
    bool
        True, for example, for an interrupted creation missing its request.
    """
    return pending.step == _step(job) or pending.observer == _OBSERVER


def report_hold(sink: DiagnosticSink | None) -> None:
    """Offer a committed hold, for example after an interrupted creation."""
    if sink is not None:
        fields: dict[str, object] = {
            "phase": "reconciliation",
            "outcome": "held_pending_readiness",
        }
        publish_diagnostic(None, Event("creation", fields), sink)


def intent(job: m.Job, key: m.Digest) -> jobs.Intent:
    """Derive the only admissible creation intent.

    Returns
    -------
    jobs.Intent
        Stable effect and observation identities for one submission.
    """
    step = _step(job.job)
    return jobs.Intent(
        step,
        m.Digest.of(step.value + key.value),
        jobs.Effect.DEPLOY,
        job.plan,
        _OBSERVER,
        jobs.Retry.NEVER,
        jobs.Recovery.NO_REPLAY,
    )


def outcome(effect: jobs.Intent, digest: m.Digest) -> jobs.Observation:
    """Bind the success observation to the exact intent.

    Returns
    -------
    jobs.Observation
        For example, the evidence is the inventory resource digest.
    """
    return jobs.Observation(effect.step, effect.attempt, jobs.Result.SUCCESS, digest)


def verified(store: RetentionStore, identity: m.Digest) -> bootstrap.Identity:
    """Revalidate all retained links inside one writer snapshot.

    Returns
    -------
    bootstrap.Identity
        The recorded identity, never authority for a new mutation.

    Raises
    ------
    LedgerReferenceError
        If any link to inventory, request or unpruned success is absent.
    """
    job = store.lookup(m.Job, identity)
    if job is None:
        raise m.LedgerReferenceError
    creation, key = registered(store, job)
    digest, target = store.readiness_record(job)
    if target.request != creation:
        raise m.LedgerReferenceError
    if store.control(identity) != "pruned":
        _success(store, job, key, digest)
    return target


def _success(
    store: RetentionStore, job: m.Job, key: m.Digest, digest: m.Digest
) -> None:
    """Require the actual completed effect and its event pair.

    Raises
    ------
    LedgerReferenceError
        When history or event references changed before pruning.
    """
    effect = intent(job, key)
    observed = outcome(effect, digest)
    completed = jobs.Attempt(effect, jobs.Phase.OUTCOME_RECORDED, observed)
    if history.recover(store, job.job) != jobs.Run(jobs.State.SUCCEEDED, (completed,)):
        raise m.LedgerReferenceError
    if store.events(job.job) != tuple(
        jobs.effect_event(job.job, c) for c in (effect, observed)
    ):
        raise m.LedgerReferenceError


def read(store: RetentionStore, identity: m.Digest) -> bootstrap.Identity:
    """Read retained evidence by job without starting or resuming work.

    Returns
    -------
    bootstrap.Identity
        For example, a pruned success retains the original marker.

    Raises (from verified and the ledger transaction)
    ------------------------------------------------
    LedgerReferenceError
        If job, request, identity, inventory or retained links disagree.
    LedgerError
        If storage cannot provide a consistent snapshot or readable history.
    TransitionError
        If the unpruned history contains an illegal transition.
    """
    with store.transaction():
        return verified(store, identity)


def before_prune(store: RetentionStore, identity: m.Digest, run: jobs.Run) -> None:
    """Check all independent creation witnesses before discarding history.

    Raises
    ------
    LedgerReferenceError
        If the proposed tombstone would hide a missing job.
    """
    job = store.lookup(m.Job, identity)
    if job is None:
        raise m.LedgerReferenceError
    facts = store.creation_facts(job)
    created = run.state is jobs.State.SUCCEEDED and (
        facts.has_request or facts.has_create_scope
    )
    if facts.has_readiness or created:
        verified(store, identity)
