"""Bind explicit host approval to immutable reviewed application inputs."""

import dataclasses as dc
import re
import typing as typ

from khufu.schemas.envelope import Exit, Failure

if typ.TYPE_CHECKING:
    from khufu.domain.contract import Check, Contract


@dc.dataclass(frozen=True, slots=True)
class HostApproval:
    """Review evidence for one declaration in one application revision."""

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
) -> PlannedChecks | Failure:
    """Require explicit approval before returning any host request.

    Returns
    -------
    PlannedChecks | Failure
        For example, plan_checks(episodic, commit) refuses its host migration.
    """
    if not re.fullmatch(r"[a-f0-9]{40}(?:[a-f0-9]{24})?", revision):
        return Failure(
            Exit.INVALID_INPUT, "INVALID_REVISION", "Expected a full commit ID"
        )
    consumed = []
    for item in contract.checks.ordered:
        if item.executor == "host":
            approval = HostApproval(contract.application, revision, item)
            if approval not in approvals:
                return Failure(
                    Exit.POLICY_REFUSAL,
                    "HOST_TRUST_REQUIRED",
                    "Review the host check before planning",
                    field=f"/checks/declarations/{item.identifier}/entrypoint",
                )
            consumed.append(approval)
    return PlannedChecks(
        contract.application, revision, contract.checks.ordered, tuple(consumed)
    )
