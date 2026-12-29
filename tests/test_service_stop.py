"""Verify pidfd cancellation with a disposable child and controlled manager.

Use the real kernel descriptor for the waiting child. Separate reply controls
ensure a reused unit name, missing PID and stale invocation never grant a stop.
"""

import asyncio
import signal
from unittest import mock

import pytest
from cmd_mox import CmdMox

from khufu.adapters.commands import stop as adapter
from khufu.adapters.commands.service_argv import unit_name
from khufu.domain.ledger import Digest
from khufu.domain.supervision import Attempt, Worker

_OWNER = Worker(Attempt(Digest(b"ghillie")), "b" * 32)


def test_pinned_stop() -> None:
    """A stable PID and invocation must still be observed after pinning."""

    async def exercise() -> None:
        """Run an independent finite process and reap it after verified exit."""
        child = await asyncio.create_subprocess_exec("/usr/bin/sleep", "20")
        try:
            with mock.patch.object(adapter, "_leader", side_effect=[child.pid, None]):
                assert not adapter.stop(_OWNER), "replacement was signalled"
            assert child.returncode is None, "stale identity stopped child"
            with mock.patch.object(adapter, "_leader", return_value=child.pid):
                assert adapter.stop(_OWNER), "matching invocation survived"
            status = await asyncio.wait_for(child.wait(), 5)
            assert status == -signal.SIGTERM, "unexpected signal"
        finally:
            if child.returncode is None:
                child.kill()
                await asyncio.wait_for(child.wait(), 5)

    asyncio.run(exercise())


@pytest.mark.parametrize(
    "pid", ["", "0", "1", "99999999999", "abc", "8\nMainPID=4", "12"]
)
def test_foreign_invocation(pid: str) -> None:
    """Reject malformed PID fields and foreign invocation at the manager boundary."""
    args = (
        "--user",
        "show",
        unit_name(_OWNER.attempt),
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


@pytest.mark.parametrize(
    ("exit_code", "state", "pid", "expected"),
    [
        (1, "active", 42, None),
        (0, "inactive", 42, None),
        (0, "active", 1, None),
        (0, "active", 42, 42),
    ],
)
def test_manager_process_evidence(
    exit_code: int, state: str, pid: int, expected: int | None
) -> None:
    """Only a successful manager read of an active service exposes its leader."""
    output = (
        f"LoadState=loaded\nActiveState={state}\nResult=success\n"
        f"InvocationID={_OWNER.invocation}\nMainPID={pid}\n"
    )
    with CmdMox() as mox:
        mox.mock("systemctl").returns(stdout=output, exit_code=exit_code)
        mox.replay()
        assert adapter._leader(_OWNER) == expected, "Incorrect candidate process"


def test_stop_without_identity() -> None:
    """Refuse an unknown attempt without querying the manager."""
    with mock.patch.object(adapter, "_leader", return_value=None) as lookup:
        assert not adapter.stop(Worker(_OWNER.attempt)), "Unclaimed stop"
        assert not adapter.stop(_OWNER), "Unknown process stopped"
        lookup.assert_called_once_with(_OWNER)


def test_lost_process_handle() -> None:
    """Losing the process before pinning must not send a signal by number."""
    with (
        mock.patch.object(adapter, "_leader", return_value=42),
        mock.patch.object(adapter, "os") as system,
        mock.patch.object(adapter.signal, "pidfd_send_signal") as send,
        mock.patch.object(system, "pidfd_open", side_effect=ProcessLookupError),
    ):
        assert not adapter.stop(_OWNER), "Disappeared process confirmed"
        send.assert_not_called()


def test_stop_escalation_is_bounded() -> None:
    """Both signal attempts must target the same pinned process and then stop."""
    with (
        mock.patch.object(adapter, "_leader", return_value=42),
        mock.patch.object(adapter, "os") as system,
        mock.patch.object(adapter, "select") as events,
        mock.patch.object(adapter.signal, "pidfd_send_signal") as send,
    ):
        system.pidfd_open.return_value = 17
        poller = events.poll.return_value
        poller.poll.return_value = []
        assert not adapter.stop(_OWNER), "Unconfirmed stop accepted"
        assert send.call_args_list == [
            mock.call(17, signal.SIGTERM),
            mock.call(17, signal.SIGKILL),
        ], "Unexpected escalation"
        assert poller.poll.call_args_list == [mock.call(5000), mock.call(5000)], (
            "Wrong deadline"
        )
        system.close.assert_called_once_with(17)
