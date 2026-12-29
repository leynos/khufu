"""One internal submission boundary shared by all verified environments.

The Ledger port resolves scoped mappings under a writer transaction.
khufu.domain.submission.decide compares the requested and stored plans.
Only committed receipts and domain refusals reach the caller. The CLI
renders acknowledgements separately, and worker dispatch belongs to the
supervisor.
"""

import typing as typ

from khufu.domain import ledger as m
from khufu.domain.submission import (
    Decision,
    Manager,
    Mode,
    Receipt,
    Refusal,
    Request,
    Session,
    Status,
    decide,
)

if typ.TYPE_CHECKING:
    from khufu.ports.ledger import Ledger


def _reserve(
    store: Ledger, request: Request, mode: Mode, *, reread: bool
) -> Receipt | Refusal:
    """Reserve the writer before deciding whether creation is required.

    Returns
    -------
    Receipt | Refusal
        Only committed job identities leave the transaction.
    """
    with store.transaction():
        existing = store.find_submission(request)
        decision = decide(request, existing[1] if existing else None)
        if decision is Decision.CONFLICT:
            return Refusal.IDEMPOTENCY_CONFLICT
        if existing:
            return Receipt(existing[0], created=False)
        if mode is Mode.FOREGROUND:
            return Refusal.USER_MANAGER_UNAVAILABLE
        if reread:
            return Refusal.LEDGER_INTEGRITY
        job = store.reserve_submission(request, store.new_job_id(), mode)
        if job is None:
            return Refusal.PLAN_NOT_FOUND
        return Receipt(job, created=True)


def _select(
    observed: Manager | Session | None, expected: Manager, request: Request
) -> Mode | None:
    """Normalize verified manager evidence before applying session policy.

    Returns
    -------
    Mode | None
        A candidate ownership mode or no safe admission.
    """
    if isinstance(observed, Manager):
        observed = Session(observed.environment, observed.uid, Status.REACHABLE)
    return observed.select(expected, request) if observed is not None else None


def submit(
    store: Ledger,
    request: Request,
    expected: Manager,
    observed: Manager | Session | None,
) -> Receipt | Refusal:
    """Reserve or replay a job, for example submit(store, request, owner, probe).

    Returns
    -------
    Receipt | Refusal
        Committed identity or a classified failure. No worker starts.
    """
    mode = _select(observed, expected, request)
    if mode is None:
        return Refusal.USER_MANAGER_UNAVAILABLE
    try:
        try:
            return _reserve(store, request, mode, reread=False)
        except m.LedgerUniqueError:
            return _reserve(store, request, mode, reread=True)
    except m.LedgerBusyError:
        return Refusal.LEDGER_BUSY
    except m.LedgerReferenceError:
        return Refusal.LEDGER_BROKEN_REFERENCE
    except m.LedgerError:
        return Refusal.LEDGER_FAILURE
