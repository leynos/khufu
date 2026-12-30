"""Plan whole-environment cleanup from authenticated identity observations.

Inventory values are opaque target-bound fingerprints. Only the worker can
authenticate them and supply a positive absence observation.
"""

import dataclasses as dc
import enum
import typing as typ

from khufu.domain.jobs import State
from khufu.domain.ledger import Inventory

if typ.TYPE_CHECKING:
    from khufu.domain.ledger import Digest


class Stage(enum.IntEnum):
    """Dependency order for a whole-environment deletion."""

    JOB = 1
    RELEASE = 2
    CUSTOM_RESOURCE = 3
    CLAIM = 4
    OPERATOR = 5
    ENVIRONMENT = 6


class Status(enum.StrEnum):
    """Policy decisions and independent cleanup results."""

    REFUSED = "refused"
    RETAINED = "retained"
    ADMITTED = "admitted"
    INCOMPLETE = "incomplete"
    SETTLED = "settled"


@dc.dataclass(frozen=True, slots=True)
class Resource:
    """A recorded fingerprint with the deletion plan's consequence."""

    identity: Inventory
    stage: Stage


@dc.dataclass(frozen=True, slots=True, kw_only=True)
class Policy:
    """Caller intent after validation, including a non-authorizing force flag."""

    environment: Digest
    primary: State
    disposable: bool
    retain_never: bool = False
    explicit_delete: bool = False
    allow_data_loss: bool = False
    force: bool = False


@dc.dataclass(frozen=True, slots=True)
class Decision:
    """Report unrecognized identities without assigning them a deletion stage."""

    status: Status
    actions: tuple[Resource, ...] = ()
    orphans: tuple[Inventory, ...] = ()


def _disposition(policy: Policy) -> Status:
    """Require a resolved run before applying the retention preference.

    Returns
    -------
    Status
        A pre-existing environment is retained absent separate authorization.
    """
    settled = {State.SUCCEEDED, State.FAILED, State.CANCELLED, State.TIMED_OUT}
    if policy.primary not in settled:
        return Status.REFUSED
    if policy.explicit_delete is True:
        return Status.ADMITTED
    failed = policy.primary is not State.SUCCEEDED
    if policy.disposable is not True or (failed and policy.retain_never is not True):
        return Status.RETAINED
    return Status.ADMITTED


def _valid_inventory(policy: Policy, recorded: tuple[Resource, ...]) -> bool:
    """Require one unambiguous owning cluster, even for an empty application.

    Returns
    -------
    bool
        False for a foreign scope or repeated fingerprint.
    """
    return all((
        sum(item.stage is Stage.ENVIRONMENT for item in recorded) == 1,
        all(item.identity.environment == policy.environment for item in recorded),
        len({item.identity for item in recorded}) == len(recorded),
    ))


def _order(item: Resource) -> tuple[Stage, bytes]:
    """Break ties by fingerprint, independent of discovery order.

    Returns
    -------
    tuple
        For example, every Job precedes the first release.
    """
    return item.stage, item.identity.resource.value


def decide(
    policy: Policy,
    recorded: tuple[Resource, ...],
    present: tuple[Inventory, ...],
    absent: tuple[Inventory, ...] = (),
) -> Decision:
    """Check all resources before admitting any effect.

    Returns
    -------
    Decision
        For example, an unobserved inventory item refuses the whole deletion.
    """
    known = {item.identity for item in recorded}
    live = set(present)
    orphans = tuple(item for item in present if item not in known)
    disposition = _disposition(policy)
    if disposition is not Status.ADMITTED:
        return Decision(disposition, orphans=orphans)
    valid = (
        _valid_inventory(policy, recorded),
        known == live.union(absent),
        live.isdisjoint(absent),
        len(live) == len(present),
        not live or any(i.stage is Stage.ENVIRONMENT and i.identity in live for i in recorded),
    )
    if not all(valid):
        return Decision(Status.REFUSED, orphans=orphans)
    actions = tuple(sorted((i for i in recorded if i.identity in live), key=_order))
    if actions and policy.allow_data_loss is not True:
        # Removing the owning kind node always discards node-local volumes.
        return Decision(Status.REFUSED)
    return Decision(Status.ADMITTED, actions)
