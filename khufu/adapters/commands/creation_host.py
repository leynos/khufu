"""Recheck explicit worker inputs around a fresh host probe."""

import typing as typ

from khufu.adapters.commands.worker_inputs import (
    WorkerInspectionError,
    WorkerPolicyError,
    worker_environment,
)
from khufu.adapters.commands.worker_tools import identities
from khufu.domain.environment import freeze
from khufu.domain.preflight import assess, unconfirmed
from khufu.domain.supervision import valid_invocation

if typ.TYPE_CHECKING:
    import collections.abc as cabc

    from khufu.adapters.commands.worker_inputs import Worker
    from khufu.domain.environment import Creation
    from khufu.domain.preflight import Readings


def check_worker(worker: Worker) -> None:
    """Reject inherited overrides before selecting any executable.

    A supervised worker also carries the INVOCATION_ID that systemd assigned.
    Accept only that addition, and only as a well-formed identity. The ledger
    claim, not this check, binds the identity to an attempt.

    Raises
    ------
    WorkerPolicyError
        On any inherited override or unexpected value.
    """
    expected = worker_environment(worker.account)
    observed = dict(worker.environment)
    if valid_invocation(observed.get("INVOCATION_ID", "")):
        del observed["INVOCATION_ID"]
    if observed != expected or worker.search_path != expected["PATH"]:
        msg = "Unexpected worker environment"
        raise WorkerPolicyError(msg)


async def probe_and_revalidate(
    request: Creation,
    worker: Worker,
    probe: cabc.Callable[[Worker], cabc.Awaitable[Readings]],
) -> None:
    """Reconstruct the request using fresh doctor observations in the worker.

    Raises
    ------
    WorkerPolicyError
        For example, a worker tool upgrade invalidates the previous request.
    WorkerInspectionError
        If fresh host evidence cannot be read.
    """
    check_worker(worker)
    uid = worker.account.uid
    selected = identities(uid, worker.search_path)
    try:
        readings = await probe(worker)
    except OSError:
        msg = "Cannot inspect worker host"
        raise WorkerInspectionError(msg) from None
    current = _reconstruct(request.environment_id, readings, worker.platform)
    check_worker(worker)
    if current != request or selected != identities(uid, worker.search_path):
        msg = "Creation inputs changed"
        raise WorkerPolicyError(msg)


def _reconstruct(environment_id: str, readings: Readings, platform: str) -> Creation:
    """Require positive evidence before rebuilding the creation inputs.

    Returns
    -------
    Creation
        The candidate derived from the observed versions and platform.

    Raises
    ------
    WorkerPolicyError
        For example, an unknown forwarding setting prevents reconstruction.
    """
    if unconfirmed(readings) or any(f.status == "failed" for f in assess(readings)):
        msg = "Worker prerequisites changed"
        raise WorkerPolicyError(msg)
    try:
        return freeze(environment_id, readings, platform)
    except ValueError:
        msg = "Worker platform changed"
        raise WorkerPolicyError(msg) from None
