"""Verify actual terminal ownership and restoration around the console."""

import contextlib
import os
import pty
import select
import signal
import sys
import termios
import time
import typing as typ

import pytest

from khufu.adapters.ledger import ledger
from khufu.application.jobs import advance
from khufu.domain.jobs import State
from tests.submission_fixture import pending_job, snapshot

if typ.TYPE_CHECKING:
    from pathlib import Path

_CHILD = """
import fcntl, os, sys, termios
os.setsid()
fcntl.ioctl(0, termios.TIOCSCTTY, 0)
from khufu.console import main
if sys.argv[1] == "exception":
    import espresso
    from khufu.tui import inspector
    class Fault(inspector.Inspector):
        def update(self, msg):
            if isinstance(msg, espresso.KeyMsg):
                print("injected", flush=True)
                raise RuntimeError("private fault")
            return super().update(msg)
    inspector.Inspector = Fault
sys.argv = ["khufu", "tui"]
raise SystemExit(main())
"""


def _until(master: int, marker: bytes) -> bytes:
    """Drain a finite transcript through a specific frame.

    Returns
    -------
    bytes
        Output including the required marker, for example No jobs.
    """
    deadline = time.monotonic() + 15
    output = bytearray()
    while marker not in output:
        remaining = max(0, deadline - time.monotonic())
        readable, _, _ = select.select([master], [], [], remaining)
        assert readable, f"Inspector never reached {marker!r}"
        output.extend(os.read(master, 4096))
        assert len(output) < 65536, "Unbounded inspector transcript"
    return bytes(output)


def _exercise(master: int, slave: int, pid: int, mode: str) -> None:
    """Require a rendered frame before injecting input, for example SIGINT."""
    frame = _until(master, b"failed" if mode == "worker" else b"No jobs.")
    assert b"\x1b[?1049h" in frame, "Alternate screen never entered"
    flags = termios.tcgetattr(slave)[3]
    assert not flags & (termios.ECHO | termios.ICANON), "Terminal still cooked"
    if mode == "interrupt":
        os.kill(pid, signal.SIGINT)
    else:
        os.write(master, b"q")
    output = _until(master, b"\x1b[?1049l")
    assert b"\x1b[?25h" in output, "Cursor remained hidden"
    if mode == "exception":
        assert b"injected" in output, "Fault was never exercised"


def _observe(master: int, slave: int, mode: str) -> int:
    """Exercise an active terminal, for example interrupt by child PID.

    Returns
    -------
    int
        Exit code after the alternate screen is left.
    """
    actions = [(os.POSIX_SPAWN_DUP2, slave, fd) for fd in range(3)]
    pid = os.posix_spawn(
        sys.executable,
        [sys.executable, "-c", _CHILD, mode],
        os.environ,
        file_actions=actions,
    )
    try:
        _exercise(master, slave, pid, mode)
        with contextlib.closing(
            os.fdopen(os.pidfd_open(pid), "rb", buffering=0)
        ) as handle:
            ready, _, _ = select.select([handle], [], [], 10)
            assert ready, "Inspector hung after restoring terminal"
    finally:
        if os.waitid(os.P_PID, pid, os.WEXITED | os.WNOHANG | os.WNOWAIT) is None:
            os.kill(pid, signal.SIGKILL)
        _, status = os.waitpid(pid, 0)
    return os.waitstatus_to_exitcode(status)


@pytest.mark.parametrize(
    ("mode", "expected"),
    [("quit", 0), ("interrupt", 130), ("exception", 70), ("worker", 0)],
)
def test_restoration(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, mode: str, expected: int
) -> None:
    """Assert the full kernel state and an unchanged failed worker history."""
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path))
    monkeypatch.setenv("TERM", "xterm")
    root = tmp_path / "khufu"
    if mode == "worker":
        job = pending_job(root)
        with ledger(root) as store:
            advance(store, job.job, State.RUNNING)
            advance(store, job.job, State.FAILED)
        history = snapshot(root)
    with contextlib.ExitStack() as stack:
        master, slave = pty.openpty()
        stack.callback(os.close, master)
        stack.callback(os.close, slave)
        termios.tcsetwinsize(slave, (28, 100))
        original = termios.tcgetattr(slave)
        status = _observe(master, slave, mode)
        assert termios.tcgetattr(slave) == original, "Terminal state changed"
        assert status == expected, "Unexpected inspector exit"
    if mode == "worker":
        assert snapshot(root) == history, "Failure observation mutated job"
