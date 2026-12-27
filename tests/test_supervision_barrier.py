"""Finite service task installed only in the isolated verification environment."""

import os
import sys
import time
from pathlib import Path

from khufu.worker import enter


def barrier() -> None:
    """Hold only a verified fixture worker, for example barrier()."""
    assert enter(), "Unverified claim"
    assert set(os.environ) <= {
        "INVOCATION_ID",
        "PATH",
        "XDG_RUNTIME_DIR",
        "DBUS_SESSION_BUS_ADDRESS",
        "LC_CTYPE",
    }, "Unexpected environment keys"
    directory = Path(sys.argv[2])
    (directory / "ready").touch(exist_ok=False)
    wait_for_release(directory)


def wait_for_release(directory: Path) -> None:
    """Bound the hold even if the submitting process exits unexpectedly.

    Raises
    ------
    TimeoutError
        If the observer does not release the task.
    """
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        if (directory / "release").exists():
            return
        time.sleep(0.05)
    message = "worker hold expired"
    raise TimeoutError(message)


if __name__ == "__main__":
    barrier()
