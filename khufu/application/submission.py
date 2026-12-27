"""One internal submission boundary shared by all verified environments."""

import secrets
import typing as typ

from khufu.domain import ledger as m
from khufu.domain.submission import Decision, Manager, Receipt, Request, decide
from khufu.schemas.envelope import Exit, Failure, Success

if typ.TYPE_CHECKING:
    from khufu.ports.ledger import Ledger


def acknowledgement(receipt: Receipt) -> Success:
    """Render a receipt, for example acknowledgement(receipt).job_id.

    Returns
    -------
    Success
        Bounded submission acknowledgement without terminal-state claims.
    """
    return Success(
        {"created": receipt.created},
        status="accepted",
        job_id="job_" + receipt.job.job.value.hex(),
        environment_id="env_" + receipt.job.environment.value.hex(),
    )


def _existing(store: Ledger, request: Request) -> tuple[m.Job, m.Plan] | None:
    """Resolve the scoped mapping through its own job and frozen plan.

    Returns
    -------
    tuple[m.Job,m.Plan] | None
        The referenced records or no mapping.

    Raises
    ------
    LedgerError
        If storage cannot substantiate the mapping.
    """
    env = request.plan.environment
    key = store.lookup(m.Idempotency, env, request.scope, request.key)
    if key is None:
        return None
    job = store.lookup(m.Job, key.job)
    message = "broken submission reference"
    if job is None or job.environment != env:
        raise m.LedgerError(message)
    plan = store.lookup(m.Plan, job.plan, env)
    if plan is None:
        raise m.LedgerError(message)
    return job, plan


def _reserve(store: Ledger, request: Request, *, reread: bool) -> Receipt | Failure:
    """Reserve the writer before deciding whether creation is required.

    Returns
    -------
    Receipt | Failure
        Only committed job identities leave the transaction.
    """
    env = request.plan.environment
    with store.transaction():
        existing = _existing(store, request)
        decision = decide(request, existing[1] if existing else None)
        if decision is Decision.CONFLICT:
            return Failure(
                Exit.CONFLICT,
                "IDEMPOTENCY_CONFLICT",
                "The key already references another plan.",
            )
        if existing:
            return Receipt(existing[0], created=False)
        if reread:
            return Failure(
                Exit.EXECUTION_FAILURE,
                "LEDGER_INTEGRITY",
                "No matching submission after a key collision.",
            )
        if store.lookup(m.Plan, request.plan.plan, env) != request.plan:
            return Failure(
                Exit.MISSING_RESOURCE,
                "PLAN_NOT_FOUND",
                "No such frozen plan in this environment.",
            )
        job = m.Job(m.Digest.of(secrets.token_bytes(32)), request.plan.plan, env)
        store.insert(job)
        store.insert(m.Idempotency(env, request.scope, request.key, job.job))
        return Receipt(job, created=True)


def submit(
    store: Ledger, request: Request, expected: Manager, observed: Manager | None
) -> Receipt | Failure:
    """Reserve or replay a job, for example submit(store, request, owner, probe).

    Returns
    -------
    Receipt | Failure
        Committed identity or a classified failure. No worker starts.
    """
    if observed != expected or expected.environment != request.plan.environment:
        return Failure(
            Exit.HOST_PREREQUISITE,
            "USER_MANAGER_UNAVAILABLE",
            "A matching user manager is required.",
        )
    try:
        try:
            return _reserve(store, request, reread=False)
        except m.LedgerUniqueError:
            return _reserve(store, request, reread=True)
    except m.LedgerBusyError:
        return Failure(
            Exit.EXECUTION_FAILURE,
            "LEDGER_BUSY",
            "Ledger writer unavailable.",
            retryable=True,
        )
    except m.LedgerError:
        return Failure(
            Exit.EXECUTION_FAILURE, "LEDGER_FAILURE", "Submission transaction failed."
        )
