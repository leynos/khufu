"""Plan inert checks against exact review evidence for host declarations.

The contract schema supplies typed check declarations, and the CLI consumes
the resulting ordered plan. This module binds approval to immutable
application inputs without invoking a check or command.
"""

import dataclasses as dc
import re
import typing as typ

from khufu.domain.check_validation import valid_checks, valid_review_fields
from khufu.domain.checks import CheckRefusal, Reason

if typ.TYPE_CHECKING:
    from khufu.domain.contract import Check, Contract


@dc.dataclass(frozen=True, slots=True)
class HostApproval:
    """Trusted caller assertion for one declaration in one revision.

    The application boundary matches this assertion to the complete typed
    declaration. The caller must obtain it from the review of the downstream
    plan and preserve the match when binding that plan to a revision.
    """

    application: str
    revision: str
    declaration: Check


@dc.dataclass(frozen=True, slots=True)
class PlannedChecks:
    """Inert ordered requests and only the approvals they consumed."""

    application: str
    revision: str
    ordered: tuple[Check, ...]
    approvals: tuple[HostApproval, ...]


def plan_checks(
    contract: Contract, revision: str, approvals: tuple[HostApproval, ...] = ()
) -> PlannedChecks | CheckRefusal:
    """Return inert declarations after matching caller-supplied host approvals.

    A ``HostApproval`` is trusted input from the application caller, not proof
    of reviewer identity. The caller is responsible for issuing it only from
    review of the downstream plan and binding that plan to this revision.
    This function validates direct domain construction, matches complete host
    declarations, and never invokes an entrypoint or command.

    Returns
    -------
    PlannedChecks | CheckRefusal
        For example, plan_checks(episodic, commit) refuses its host migration.
    """
    if not isinstance(revision, str) or not re.fullmatch(
        r"[a-f0-9]{40}(?:[a-f0-9]{24})?", revision
    ):
        return CheckRefusal(Reason.REVISION)
    if not valid_checks(contract):
        return CheckRefusal(Reason.CHECKS)
    if not isinstance(approvals, tuple) or not all(
        _valid_approval(item) for item in approvals
    ):
        return CheckRefusal(Reason.APPROVAL)
    return _authorize(contract, revision, approvals)


def _valid_approval(item: object) -> bool:
    """Validate the typed assertion before relying on dataclass equality.

    Returns
    -------
    bool
        True for a well-formed assertion, which may still be stale.
    """
    return (
        isinstance(item, HostApproval)
        and isinstance(item.application, str)
        and isinstance(item.revision, str)
        and valid_review_fields(item.declaration)
    )


def _authorize(
    contract: Contract, revision: str, approvals: tuple[HostApproval, ...]
) -> PlannedChecks | CheckRefusal:
    """Match each complete host declaration against explicit evidence.

    Returns
    -------
    PlannedChecks | CheckRefusal
        The matching plan or first missing approval.
    """
    consumed = []
    for item in contract.checks.ordered:
        if item.executor == "host":
            approval = HostApproval(contract.application, revision, item)
            if approval not in approvals:
                return CheckRefusal(Reason.HOST_TRUST, item.identifier)
            consumed.append(approval)
    return PlannedChecks(
        contract.application, revision, contract.checks.ordered, tuple(consumed)
    )
