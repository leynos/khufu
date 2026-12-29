"""Project approved, inert declarations into ordered plan commitments.

The check planner owns validation and host trust. This boundary commits to
its result without carrying entrypoints, image references or Secret names into
the stored selection.
"""

import json
import typing as typ

from khufu.application.checks import plan_checks
from khufu.domain.checks import CheckRefusal
from khufu.domain.ledger import Digest
from khufu.domain.plans import Selection

if typ.TYPE_CHECKING:
    from khufu.application.checks import HostApproval, PlannedChecks
    from khufu.domain.contract import Check, Contract


def _digest(domain: str, plan: PlannedChecks, item: Check) -> Digest:
    """Commit to the v1 field order independently of dataclass implementation.

    Returns
    -------
    Digest
        A declaration or review scoped to the exact application revision.
    """
    fields = (
        item.identifier,
        item.category,
        item.dependencies,
        item.executor,
        item.deadline_seconds,
        item.required,
        item.result_schema,
        item.artefacts,
        item.entrypoint,
        item.image,
        item.secret_refs,
    )
    data = (domain, plan.application, plan.revision, fields)
    return Digest.of(json.dumps(data, separators=(",", ":")).encode())


def project_checks(
    contract: Contract, revision: str, approvals: tuple[HostApproval, ...] = ()
) -> tuple[Selection, ...] | CheckRefusal:
    """Project the check planner's result without performing its effects.

    Returns
    -------
    tuple[Selection, ...] | CheckRefusal
        For example, project_checks(episodic, revision) preserves the
        missing approval refusal for the host migration.
    """
    plan = plan_checks(contract, revision, approvals)
    if isinstance(plan, CheckRefusal):
        return plan
    reviews = {
        approval.declaration.identifier: _digest(
            "khufu.check.authorization.v1", plan, approval.declaration
        )
        for approval in plan.approvals
    }
    return tuple(
        Selection(
            identifier=item.identifier,
            declaration=_digest("khufu.check.declaration.v1", plan, item),
            executor=item.executor,
            authorization=reviews.get(item.identifier),
        )
        for item in plan.ordered
    )
