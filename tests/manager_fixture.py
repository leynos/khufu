"""Observe supervised dispatch against committed job and attempt records."""

import typing as typ

import pytest

from khufu.adapters.ledger import ledger
from khufu.application.jobs import recover
from khufu.domain import supervision as svc
from khufu.domain.jobs import State
from khufu.domain.ledger import Digest
from khufu.domain.submission import Manager
from khufu.domain.supervision import Accepted, Attempt, Observation, Start

if typ.TYPE_CHECKING:
    from pathlib import Path

ENV = Digest(b"episodic")
OWNER = Manager(ENV, 1001)
ABSENT = Observation(svc.Load.ABSENT, svc.Activity.IDLE, svc.Outcome.SUCCESS, "")


class ManagerFixture:
    """Observe commit order over an independent database connection."""

    def __init__(self, path: Path) -> None:
        """Begin with a reachable manager but no service."""
        self.path = path
        self.owner: Manager | None = OWNER
        self.reply: Start | Accepted = Start.UNCERTAIN
        self.seen = ABSENT
        self.calls: list[Attempt] = []

    def probe(self, environment: Digest) -> Manager | None:
        """Return the chosen host evidence.

        Returns
        -------
        Manager | None
            Available owner.
        """
        if environment != ENV:
            pytest.fail("Wrong manager environment")
        return self.owner

    def start(self, attempt: Attempt) -> Start | Accepted:
        """Reopen storage at dispatch to prove both commits precede it.

        Returns
        -------
        Start | Accepted
            Configured reply.
        """
        self.calls.append(attempt)
        with ledger(self.path) as reader:
            worker = reader.worker(attempt.job)
            if worker is None:
                pytest.fail("Uncommitted dispatch")
            if worker.attempt != attempt:
                pytest.fail("Wrong worker attempt")
            state = recover(reader, attempt.job).state
            if state is not State.QUEUED:
                pytest.fail("Worker ran before start")
        return self.reply

    def inspect(self, attempt: Attempt) -> Observation:
        """Read a fixed observation for the selected attempt only.

        Returns
        -------
        Observation
            Selected service state.
        """
        if attempt != self.calls[0]:
            pytest.fail("Unexpected inspection")
        return self.seen
