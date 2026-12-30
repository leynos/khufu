"""Sequence acknowledged evidence and supervised cleanup without hiding errors."""

import dataclasses as dc
import typing as typ

from khufu.application.evidence import preserve
from khufu.domain.cleanup import Status, decide

if typ.TYPE_CHECKING:
    import collections.abc as cabc

    from khufu.application.evidence import Capture
    from khufu.domain.cleanup import Policy, Resource
    from khufu.domain.jobs import State
    from khufu.domain.ledger import Digest, Inventory


@dc.dataclass(frozen=True, slots=True, kw_only=True)
class Execution:
    """The worker's bounded observations and controlled effect boundary.

    The settlement operation must reauthenticate the target and condition
    each deletion on its recorded identity. Return true only after durable
    intent, deletion or observed absence, and confirmed settlement before
    the deadline, including finalizers. A lost observation fails closed.
    """

    recorded: tuple[Resource, ...]
    present: tuple[Inventory, ...]
    absent: tuple[Inventory, ...]
    store: cabc.Callable[[bytes], Digest]
    settle: cabc.Callable[[Resource], bool]


@dc.dataclass(frozen=True, slots=True)
class Result:
    """The original validation outcome and independent cleanup disposition."""

    primary: State
    status: Status
    orphans: tuple[Inventory, ...]


def _execute(actions: tuple[Resource, ...], worker: Execution) -> Status:
    """Stop at the first uncertain effect to keep dependencies available.

    Returns
    -------
    Status
        For example, a stuck finalizer leaves cleanup incomplete.
    """
    for action in actions:
        if worker.settle(action) is not True:
            return Status.INCOMPLETE
    return Status.SETTLED


def cleanup(policy: Policy, capture: Capture, worker: Execution) -> Result:
    """Preserve diagnostic evidence before executing admitted actions.

    Returns
    -------
    Result
        For example, loss of a storage acknowledgement prevents deletion.
    """
    decision = decide(policy, worker.recorded, worker.present, worker.absent)
    status = decision.status
    try:
        if preserve(capture, worker.store) is None:
            status = Status.INCOMPLETE
        elif status is Status.ADMITTED:
            status = _execute(decision.actions, worker)
    except OSError:
        status = Status.INCOMPLETE
    return Result(policy.primary, status, decision.orphans)
