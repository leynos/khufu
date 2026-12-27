"""Internal installed service and ExecStopPost composition root."""

import os
import sys
import time
import uuid
from pathlib import Path

from khufu.adapters.commands.supervision import START_SECONDS, UserServices
from khufu.adapters.ledger import ledger
from khufu.adapters.ledger_schema import restore_digest
from khufu.application.supervision import claim, finalize
from khufu.domain.supervision import Attempt, Stop


def enter() -> bool:
    """Persist verified ownership before work, for example enter().

    Returns
    -------
    bool
        True only after a committed claim or verified finalization.
    """
    action, path, digest, number = sys.argv[1:]
    attempt = Attempt(restore_digest(bytes.fromhex(digest)), int(number))
    directory = Path(path)
    identity = os.environ.get("INVOCATION_ID", "")
    if (
        not Path("/proc/self/cgroup")
        .read_text(encoding="utf-8")
        .strip()
        .endswith("/" + attempt.unit)
    ):
        return False
    with ledger(directory) as store:
        if action == "finalize":
            stop = Stop(
                os.getenv("SERVICE_RESULT"), os.getenv("EXIT_STATUS"), uuid.uuid4().hex
            )
            return finalize(store, attempt, identity, stop)
        # Type=exec can start Python before the launcher has committed the receipt.
        deadline = time.monotonic() + START_SECONDS + 1
        while not getattr(store.worker(attempt.job), "invocation", None):
            if time.monotonic() >= deadline:
                return False
            time.sleep(0.05)
        seen = UserServices(directory).inspect(attempt)
        return action == "run" and claim(store, attempt, identity, seen)


if __name__ == "__main__":
    # A worker has no executable application operation until the next slice.
    sys.exit(0 if enter() and sys.argv[1] == "finalize" else 7)
