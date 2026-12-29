"""Submit real test job graphs through the verified image worker boundary."""

import typing as typ

from khufu.adapters.mutation_lock import EnvironmentLocks
from khufu.application.images import ImageWorker, execute
from khufu.application.supervision import claim
from khufu.domain.supervision import Attempt, Worker
from tests import job_fixture as graph
from tests.service_fixture import active_service

if typ.TYPE_CHECKING:
    from pathlib import Path

    from khufu.ports.images import FrozenBuild
    from khufu.ports.supervision import ControlStore

_UID = "a" * 32
OWNER = Worker(Attempt(graph.JOB), _UID)


def start_worker(store: ControlStore, *, invocation: str = _UID) -> None:
    """Require the queued test job to match the observed invocation.

    Raises
    ------
    AssertionError
        If the durable fixture does not admit its worker.
    """
    graph.enqueue_supervised(store)
    with store.transaction():
        store.save_worker(OWNER)
    seen = active_service(invocation)
    if not claim(store, OWNER.attempt, _UID, seen):
        message = "Image worker claim failed"
        raise AssertionError(message)


def run_build(store: ControlStore, directory: Path, frozen: FrozenBuild) -> str | None:
    """Use the same ledger root for independent lock descriptions.

    Returns
    -------
    str | None
        Verified image ID or confirmed failure.
    """
    worker = ImageWorker(OWNER, EnvironmentLocks(directory), timeout=0)
    return execute(store, worker, graph.STEP, frozen)
