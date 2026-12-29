"""Submit real test job graphs through the verified image worker boundary."""

import contextlib
import sqlite3
import typing as typ
from unittest import mock

from khufu.adapters.mutation_lock import EnvironmentLocks
from khufu.application.images import ImageWorker, execute
from khufu.application.supervision import claim
from khufu.domain.supervision import Attempt, Worker
from tests import job_fixture as graph
from tests.service_fixture import active_service

if typ.TYPE_CHECKING:
    import collections.abc as cabc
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


@contextlib.contextmanager
def observe_reopen(directory: Path) -> cabc.Generator[None]:
    """Watch for a child or a committed ledger change across a read.

    Yields
    ------
    None
        A window observed from an independent connection.

    Raises
    ------
    AssertionError
        A child started or another connection committed a change.
    """
    with (
        contextlib.closing(sqlite3.connect(directory / "ledger.db")) as observer,
        mock.patch("subprocess.Popen", side_effect=AssertionError) as child,
    ):
        before = observer.execute("PRAGMA data_version").fetchone()
        try:
            yield
        finally:
            child.assert_not_called()
            after = observer.execute("PRAGMA data_version").fetchone()
            if before is None or before != after:
                message = "Reopening changed the durable ledger"
                raise AssertionError(message)
