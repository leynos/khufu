"""Verify pidfd cancellation with a disposable child and controlled manager.

Use the real kernel descriptor for the waiting child. Separate reply controls
ensure a reused unit name, missing PID and stale invocation never grant a stop.
"""

import multiprocessing as mp
import signal
import typing as typ
from unittest import mock

import pytest
from cmd_mox import CmdMox

from khufu.adapters.commands import stop as adapter
from khufu.domain.ledger import Digest
from khufu.domain.supervision import Attempt, Worker

if typ.TYPE_CHECKING:
    from multiprocessing.synchronize import Event

_OWNER = Worker(Attempt(Digest(b"ghillie")), "b" * 32)


def _pause(ready: Event) -> None:
    """Remain alive until the verified leader receives SIGTERM."""
    ready.set()
    signal.pause()


def test_pinned_stop() -> None:
    """A stable PID and invocation must still be observed after pinning."""
    context = mp.get_context("spawn")
    ready = context.Event()
    child = context.Process(target=_pause, args=(ready,))
    child.start()
    try:
        assert ready.wait(10), "worker never started"
        with mock.patch.object(adapter, "_leader", side_effect=[child.pid, None]):
            assert not adapter.stop(_OWNER), "replacement was signalled"
        assert child.is_alive(), "stale identity stopped child"
        with mock.patch.object(adapter, "_leader", return_value=child.pid):
            assert adapter.stop(_OWNER), "matching invocation survived"
        child.join(timeout=5)
        assert child.exitcode == -signal.SIGTERM, "unexpected signal"
    finally:
        if child.is_alive():
            child.kill()
            child.join(timeout=5)
        child.close()


@pytest.mark.parametrize(
    "pid", ["", "0", "1", "99999999999", "abc", "8\nMainPID=4", "12"]
)
def test_foreign_invocation(pid: str) -> None:
    """Reject malformed PID fields and foreign invocation at the manager boundary."""
    args = (
        "--user",
        "show",
        _OWNER.attempt.unit,
        "--property=LoadState,ActiveState,Result,InvocationID,MainPID",
    )
    output = (
        "LoadState=loaded\nActiveState=active\nResult=success\n"
        f"InvocationID={'a' * 32}\nMainPID={pid}\n"
    )
    with CmdMox() as mox:
        mox.mock("systemctl").with_args(*args).returns(stdout=output, exit_code=0)
        mox.replay()
        assert adapter._leader(_OWNER) is None, "foreign invocation accepted"
