"""Internal installed service and ExecStopPost composition root."""

import os
import sys
from pathlib import Path

from khufu.adapters.commands.supervision import UserServices
from khufu.adapters.ledger import ledger
from khufu.application.supervision import claim, finalize
from khufu.domain.ledger import Digest
from khufu.domain.supervision import Attempt, Stop


def enter() -> bool:
    """Persist verified ownership before work, for example enter().

    Returns
    -------
    bool
        True only after a committed claim or verified finalization.
    """
    action, path, digest, number = sys.argv[1:]
    attempt = Attempt(Digest._restore(bytes.fromhex(digest)), int(number))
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
            stop = Stop(os.getenv("SERVICE_RESULT"), os.getenv("EXIT_STATUS"))
            return finalize(store, attempt, identity, stop)
        seen = UserServices(directory).inspect(attempt)
        return action == "run" and claim(store, attempt, identity, seen)


if __name__ == "__main__":
    # A worker has no executable application operation until the next slice.
    sys.exit(0 if enter() and sys.argv[1] == "finalize" else 7)
