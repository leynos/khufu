"""Prepare environment submissions from trusted, plan-bound observations.

Only the target verifier can attest ownership, policy and current identity.
No action here opens a cluster or starts a worker.
"""

import dataclasses as dc
import enum
import typing as typ

from khufu.domain.submission import Request

if typ.TYPE_CHECKING:
    from khufu.domain.ledger import Digest, Plan


class Action(enum.StrEnum):
    """Closed environment mutation paths."""

    CREATE = "create"
    UPDATE = "update"
    DELETE = "delete"


class Denied(enum.Enum):
    """Refusals before a ledger transaction."""

    POLICY = enum.auto()
    TARGET = enum.auto()
    CONSENT = enum.auto()


@dc.dataclass(frozen=True, slots=True, kw_only=True)
class Admission:
    """Trusted commitments for one verified plan and environment.

    Creation has a preallocated environment and no existing cluster.
    Recorded and observed digests commit to node, CA and marker together.
    """

    action: Action
    plan: Plan
    recorded: Digest | None
    observed: Digest | None
    owner: Digest | None
    permitted: bool
    force: bool = False
    allow_data_loss: bool = False


@dc.dataclass(frozen=True, slots=True)
class Preview:
    """Consequences without a key or permission to submit."""

    action: Action
    plan: Plan
    loses_volumes: bool = dc.field(kw_only=True)


def _matches(target: Admission) -> bool:
    """Compare independently verified observations with the owning record.

    Returns
    -------
    bool
        For example, a missing owner invalidates an update.
    """
    if target.action is Action.CREATE:
        return all(
            value is None for value in (target.recorded, target.observed, target.owner)
        )
    return (
        target.recorded is not None
        and target.recorded == target.observed
        and target.owner == target.plan.environment
    )


def prepare(
    target: Admission,
    key: Digest,
    *,
    dry_run: bool = False,
) -> Request | Preview | Denied:
    """Select a safe preview or a request for the scoped reservation service.

    Returns
    -------
    Request | Preview | Denied
        For example, prepare(deletion, key, dry_run=True) discloses volume
        loss without constructing a submittable request.
    """
    if target.permitted is not True or not isinstance(target.action, Action):
        return Denied.POLICY
    if not _matches(target):
        return Denied.TARGET
    deletion = target.action is Action.DELETE
    if dry_run:
        return Preview(target.action, target.plan, loses_volumes=deletion)
    if target.force is not deletion or target.allow_data_loss is not deletion:
        return Denied.CONSENT
    return Request(target.plan, ("environment", target.action.value), key)
