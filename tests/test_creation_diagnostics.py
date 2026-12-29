"""Creation diagnostics must report only settled public classifications."""

import asyncio
import base64
import dataclasses as dc
import json
import secrets
import typing as typ
from unittest import mock
from urllib.parse import quote

import pytest

from khufu.adapters.ledger import ledger
from khufu.adapters.mutation_lock import EnvironmentLocks
from khufu.application import creation_job as creation
from khufu.application import jobs as history
from khufu.application import readiness
from khufu.domain import bootstrap, jobs
from khufu.domain import ledger as m
from tests import test_creation_readiness as views
from tests import test_creation_recovery as recovery
from tests.submission_fixture import snapshot

if typ.TYPE_CHECKING:
    from pathlib import Path


@dc.dataclass(slots=True)
class _Sink:
    """Collect a message only after independently reacquiring both resources."""

    root: Path
    work: creation.Work
    broken: bool
    messages: list[str] = dc.field(default_factory=list)

    def emit(self, message: str) -> bool:
        """Simulate both a rejecting queue and a throwing handler.

        Returns
        -------
        bool
            Always false on ordinary rejection.

        Raises
        ------
        OSError
            If the handler fails after receiving the serialized message.
        """
        env = creation.request(self.work.creation, self.work.key).plan.environment
        with (
            EnvironmentLocks(self.root).hold(env, 0),
            ledger(self.root) as db,
            db.transaction(),
        ):
            self.messages.append(message)
        if self.broken:
            raise OSError("offline")
        return False

    def check(self, phase: str, outcome: str) -> None:
        """Require one bounded event with exactly the expected classification."""
        (line,) = self.messages
        assert len(line.encode()) <= 128, "Unbounded diagnostic"
        assert json.loads(line) == {
            "message": "creation",
            "fields": {"phase": phase, "outcome": outcome},
        }, "Unexpected public fields"


@pytest.mark.parametrize("broken", [True, False])
def test_child_error(tmp_path: Path, *, broken: bool) -> None:
    """A handler cannot hide the original error or learn any exception detail."""
    token = "probe/?=" + secrets.token_hex(16)
    forms = (token, quote(token, safe=""), base64.b64encode(token.encode()).decode())
    error = OSError(" ".join(forms))
    child = mock.AsyncMock(side_effect=error)
    with ledger(tmp_path) as store:
        work = creation.reconstruct(store, recovery._claim(store, "running"))
        sink = _Sink(tmp_path, work, broken)
        service = creation.CreationWorker(store, EnvironmentLocks(tmp_path), sink)
        with pytest.raises(OSError, match="probe") as caught:
            asyncio.run(service.execute(work, child))
        assert caught.value is error, "Sink replaced original error"
        child.assert_awaited_once_with(work.creation)
        assert not any(form in line for form in forms for line in sink.messages), (
            "Exception leaked"
        )
        sink.check("child", "failure")
        (pending,) = history.recover(store, work.owner.attempt.job).attempts
        assert pending.outcome is None, "Invented completion"


@pytest.mark.parametrize("broken", [True, False])
@pytest.mark.parametrize("complete", [True, False])
def test_commit(tmp_path: Path, *, broken: bool, complete: bool) -> None:
    """Rejection must preserve a committed identity or an uncertain reply."""
    with ledger(tmp_path) as store:
        locks = EnvironmentLocks(tmp_path)
        work = (
            views._start(store)
            if complete
            else creation.reconstruct(store, recovery._claim(store, "running"))
        )
        sink = _Sink(tmp_path, work, broken)
        service = creation.CreationWorker(store, locks, sink)
        job = work.owner.attempt.job
        if complete:
            samples = (views._ORIGIN, views._SAMPLE, views._SAMPLE)
            source = mock.Mock(observe=mock.AsyncMock(return_value=samples))
            target = asyncio.run(service.complete(work, source))
            assert readiness.read(store, job) == target, "Lost identity"
            sink.check("readiness", "succeeded")
        else:
            child = mock.AsyncMock(return_value=0)
            asyncio.run(service.execute(work, child))
            assert history.recover(store, job).state is jobs.State.INDETERMINATE, (
                "False success"
            )
            sink.check("reply", "indeterminate")


@pytest.mark.parametrize(
    ("error", "reason"),
    [
        (bootstrap.TargetMismatchError, "target"),
        (m.LedgerError, "ledger"),
        (jobs.TransitionError, "transition"),
        (asyncio.CancelledError, "interrupted"),
    ],
)
def test_observation(tmp_path: Path, error: type[BaseException], reason: str) -> None:
    """Observation failure preserves the open intent and exact exception."""
    with ledger(tmp_path) as store:
        work = views._start(store)
        sink = _Sink(tmp_path, work, broken=True)
        fault = error()
        source = mock.Mock(observe=mock.AsyncMock(side_effect=fault))
        before = snapshot(tmp_path)
        service = creation.CreationWorker(store, EnvironmentLocks(tmp_path), sink)
        with pytest.raises(error) as caught:
            asyncio.run(service.complete(work, source))
        assert caught.value is fault, "Changed observation failure"
        sink.check("observe", reason)
        assert snapshot(tmp_path) == before, "Diagnostic changed the ledger"


def test_pending(tmp_path: Path) -> None:
    """A missing intent rejects completion before external observations."""
    with ledger(tmp_path) as store:
        work = creation.reconstruct(store, recovery._claim(store, "running"))
        sink = _Sink(tmp_path, work, broken=True)
        service = creation.CreationWorker(store, EnvironmentLocks(tmp_path), sink)
        evidence = mock.Mock(observe=mock.AsyncMock())
        before = snapshot(tmp_path)
        with pytest.raises(jobs.TransitionError):
            asyncio.run(service.complete(work, evidence))
        evidence.observe.assert_not_called()
        sink.check("pending", "transition")
        assert snapshot(tmp_path) == before, "Invented pending intent"
