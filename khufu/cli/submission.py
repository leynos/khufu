"""Translate internal reservation outcomes into the machine protocol.

Rendering after the transaction keeps command exits and public identifiers
independent of storage and worker supervision.
"""

from khufu.domain.submission import Receipt, Refusal
from khufu.schemas.envelope import Exit, Failure, Success

_ERRORS = {
    Refusal.IDEMPOTENCY_CONFLICT: (
        Exit.CONFLICT,
        "The key already references another plan.",
    ),
    Refusal.LEDGER_INTEGRITY: (
        Exit.EXECUTION_FAILURE,
        "No matching submission after a key collision.",
    ),
    Refusal.PLAN_NOT_FOUND: (
        Exit.MISSING_RESOURCE,
        "No such frozen plan in this environment.",
    ),
    Refusal.USER_MANAGER_UNAVAILABLE: (
        Exit.HOST_PREREQUISITE,
        "A matching user manager is required.",
    ),
    Refusal.LEDGER_BUSY: (Exit.EXECUTION_FAILURE, "Ledger writer unavailable."),
    Refusal.LEDGER_BROKEN_REFERENCE: (
        Exit.EXECUTION_FAILURE,
        "Submission mapping does not resolve to its job and plan.",
    ),
    Refusal.LEDGER_FAILURE: (Exit.EXECUTION_FAILURE, "Submission transaction failed."),
}


def failure(reason: Refusal) -> Failure:
    """Render a refusal, for example failure(Refusal.LEDGER_BUSY).retryable.

    Returns
    -------
    Failure
        Safe message and stable exit classification for the caller.
    """
    status, message = _ERRORS[reason]
    return Failure(
        status, reason.name, message, retryable=reason is Refusal.LEDGER_BUSY
    )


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
