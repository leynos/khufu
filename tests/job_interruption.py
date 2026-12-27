"""Run an isolated worker with abrupt exits around the effect boundary."""

import os
import sys
from pathlib import Path
from unittest import mock

from khufu.adapters.ledger import ledger
from khufu.application.jobs import advance, recover
from khufu.domain import jobs as j
from khufu.domain.ledger import EventKind
from tests.job_fixture import FIRST, JOB, observed


def _effect(path: Path) -> None:
    """Verify visibility through an independent connection before acting.

    Raises
    ------
    RuntimeError
        If a writer reached the effect without a durable matching intent.
    """
    with ledger(path) as observer:
        (intent,) = recover(observer, JOB).attempts
        (event,) = observer.events(JOB)
        if intent.intent != FIRST or event.kind is not EventKind.INTENT:
            message = "missing committed intent"
            raise RuntimeError(message)
    (path / "effect").touch(exist_ok=False)


def _worker(path: Path, point: str) -> None:
    """Stop with a distinct exit code at each required interruption point."""
    with ledger(path) as writer:
        advance(writer, JOB, FIRST)
        if point != "before":
            _effect(path)
        if point in {"before", "after"}:
            os._exit(21 if point == "before" else 22)
        with mock.patch.object(writer, "record", side_effect=lambda *_: os._exit(23)):
            advance(writer, JOB, observed(j.Result.SUCCESS))


if __name__ == "__main__":
    _worker(Path(sys.argv[1]), sys.argv[2])
