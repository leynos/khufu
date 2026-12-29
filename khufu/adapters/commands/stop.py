"""Stop only the verified invocation of a local supervised job.

A name-only systemctl stop races service collection and unit recreation.
Open a Linux pidfd, then re-read the manager identity and main PID. Signals
target only the pinned leader. Its exit puts the remaining control group
under the service manager's bounded stop policy and finalizer.
"""

import asyncio
import contextlib
import os
import select
import signal
import typing as typ

from khufu.adapters.commands import _systemctl
from khufu.adapters.commands.service_argv import unit_name
from khufu.adapters.commands.supervision import INSPECT_SECONDS, _parse, _run
from khufu.domain.supervision import valid_invocation

if typ.TYPE_CHECKING:
    from khufu.domain.supervision import Worker

_MAX_PID = 4194304
_GRACE_MS = 5000


def _main_pid(lines: list[str]) -> int | None:
    """Extract a single bounded MainPID from the manager response.

    Returns
    -------
    int | None
        A candidate PID above one, or None for ambiguous or unsafe input.
    """
    pids = [line[8:] for line in lines if line.startswith("MainPID=")]
    if len(pids) != 1 or not pids[0].isdecimal():
        return None
    if len(pids[0]) > len(str(_MAX_PID)):
        return None
    pid = int(pids[0])
    return pid if 1 < pid <= _MAX_PID else None


def _leader(owner: Worker) -> int | None:
    """Check a live manager identity, for example _leader(claimed).

    Returns
    -------
    int | None
        A candidate PID, never by itself sufficient to signal.
    """
    command = _systemctl(
        "--user",
        "show",
        unit_name(owner.attempt),
        "--property=LoadState,ActiveState,Result,InvocationID,MainPID",
    )
    reply = asyncio.run(_run(command, INSPECT_SECONDS))
    if not reply or reply.exit_code:
        return None
    lines: list[str] = list((reply.stdout or "").splitlines())
    pid = _main_pid(lines)
    if pid is None:
        return None
    properties = "\n".join(line for line in lines if not line.startswith("MainPID="))
    seen = _parse(properties)
    if not seen or not seen.matches(owner.invocation):
        return None
    return pid if seen.running else None


def _signal_leader(fd: int) -> bool:
    """Escalate only through the authenticated process descriptor.

    Returns
    -------
    bool
        Whether the kernel observed exit before the second deadline.
    """
    poller = select.poll()
    poller.register(fd, select.POLLIN)
    for request in (signal.SIGTERM, signal.SIGKILL):
        signal.pidfd_send_signal(fd, request)
        if poller.poll(_GRACE_MS):
            return True
    return False


def stop(owner: Worker) -> bool:
    """Request a bounded local stop, for example stop(claimed).

    Returns
    -------
    bool
        True only for observed process exit. Application reconciliation
        still requires durable worker and effect evidence.
    """
    if not valid_invocation(owner.invocation) or owner.denied:
        return False
    pid = _leader(owner)
    if pid is None or owner.stop:
        return False
    try:
        with contextlib.ExitStack() as stack:
            fd = os.pidfd_open(pid)
            stack.callback(os.close, fd)
            if _leader(owner) != pid or pid == os.getpid():
                return False
            return _signal_leader(fd)
    except OSError:
        return False
