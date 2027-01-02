"""One independently initialized participant in an SQLite submission race.

Call khufu.application.submission after the parent releases the barrier.
"""

import dataclasses as dc
import sys
import time
from pathlib import Path

from khufu.adapters.ledger import ledger
from khufu.application.submission import submit
from khufu.cli.submission import failure
from khufu.domain.ledger import Digest
from khufu.domain.submission import Receipt
from tests.submission_fixture import MANAGER, REQUEST


def contend(path: Path, side: str, variant: str) -> None:
    """Wait for both contenders to be ready and submit exactly once.

    Raises
    ------
    TimeoutError
        If the parent does not release the barrier.
    """
    plan = dc.replace(REQUEST.plan, plan=Digest.of(variant.encode()))
    request = dc.replace(REQUEST, plan=plan)
    if variant == "environment":
        request = dc.replace(REQUEST, operation=("environment", "create"))
    with ledger(path) as store:
        (path / side).touch(exist_ok=False)
        deadline = time.monotonic() + 15
        while not (path / "release").exists():
            if time.monotonic() >= deadline:
                raise TimeoutError
            time.sleep(0.01)
        outcome = submit(store, request, MANAGER, MANAGER)
        if isinstance(outcome, Receipt):
            print(
                "created" if outcome.created else "replayed",
                outcome.job.job.value.hex(),
            )
        else:
            error = failure(outcome)
            print(error.code, int(error.exit))


if __name__ == "__main__":
    contend(Path(sys.argv[1]), sys.argv[2], sys.argv[3])
