"""Translate check planning refusals to machine diagnostics.

The planning service identifies the rejected input. This adapter alone owns
the exit classification, diagnostic text and field pointers.
"""

import typing as typ

from khufu.domain.checks import Reason, identifier

if typ.TYPE_CHECKING:
    from khufu.domain.checks import CheckRefusal
from khufu.schemas.envelope import Exit, Failure


def failure(refusal: CheckRefusal) -> Failure:
    """Classify invalid data and policy refusals for the CLI.

    Returns
    -------
    Failure
        For example, a missing host approval identifies the entrypoint.
    """
    if refusal.reason is Reason.REVISION:
        return Failure(
            Exit.INVALID_INPUT, "INVALID_REVISION", "Expected a full commit ID"
        )
    if refusal.reason is Reason.APPROVAL:
        return Failure(
            Exit.INVALID_INPUT,
            "INVALID_APPROVAL",
            "Expected typed host approvals",
            field="/checks",
        )
    if refusal.reason is Reason.HOST_TRUST and identifier(refusal.identifier):
        return Failure(
            Exit.POLICY_REFUSAL,
            "HOST_TRUST_REQUIRED",
            "Review the host check before planning",
            field=f"/checks/declarations/{refusal.identifier}/entrypoint",
        )
    return Failure(
        Exit.INVALID_INPUT,
        "INVALID_CHECKS",
        "Check declarations are malformed or unordered",
        field="/checks",
    )
