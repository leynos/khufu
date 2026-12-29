"""Generate creation histories through a real ledger with an independent model."""

import asyncio
import dataclasses as dc
from unittest import mock

import pytest
from hypothesis import settings, stateful
from hypothesis import strategies as st

from khufu.adapters.mutation_lock import EnvironmentLocks
from khufu.application import creation_job as creation
from khufu.application import jobs as history
from khufu.application import lifecycle, readiness, supervision
from khufu.domain import bootstrap, identity_codec, jobs
from khufu.domain import ledger as m
from khufu.domain.submission import Manager, Receipt
from khufu.domain.supervision import Stop
from tests import test_creation_readiness as views
from tests.submission_fixture import snapshot
from tests.test_creation_recovery import _claim
from tests.test_job_state_machine_hypothesis import LedgerMachine


@dc.dataclass(slots=True)
class _Case:
    """Track only events permitted by the model, independent of stored history."""

    work: creation.Work
    job: m.Job
    started: bool = False
    cancelled: bool = False
    ready: bool = False
    stopped: bool = False
    pruned: bool = False

    @property
    def sample(self) -> bootstrap.Observation:
        """Bind the witness to this environment's private client.

        Returns
        -------
        bootstrap.Observation
            For example, east requires kind-east.
        """
        client = dc.replace(
            views._SAMPLE.client, context=f"kind-{self.work.creation.environment_id}"
        )
        return dc.replace(views._SAMPLE, client=client)

    @property
    def active(self) -> bool:
        """Check model authority, for example after a late cancellation.

        Returns
        -------
        bool
            Whether this worker can still request an effect.
        """
        return not (self.cancelled or self.ready or self.stopped)


class CreationMachine(LedgerMachine):
    """Reuse two keys in each of two independent environments."""

    admissions = stateful.Bundle("admissions")

    def __init__(self) -> None:
        """Give each generated history a separate real database."""
        super().__init__()
        self.worker = creation.CreationWorker(
            self.store, EnvironmentLocks(self.directory)
        )
        self.cases: dict[int, _Case] = {}

    @stateful.rule(target=admissions, slot=st.integers(0, 3))
    def admit(self, slot: int) -> int:
        """Claim a new pair or require an exact replay.

        Returns
        -------
        int
            An index available for later generated operations.
        """
        if slot in self.cases:
            self.replay(slot)
        else:
            name = ("east", "west")[slot // 2]
            key = m.Digest.of(bytes([slot % 2]))
            owner = _claim(self.store, "running", key, name)
            job = self.store.lookup(m.Job, owner.attempt.job)
            assert job is not None, "Claimed an absent job"
            work = creation.reconstruct(self.store, owner)
            assert work.creation.environment_id == name, "Crossed environments"
            assert work.key == key, "Crossed caller keys"
            self.cases[slot] = _Case(work, job)
        return slot

    @stateful.rule(slot=admissions)
    def replay(self, slot: int) -> None:
        """Require the same receipt without an additional effect."""
        case = self.cases[slot]
        manager = Manager(case.job.environment, 1000)
        candidate = creation.Candidate(case.work.creation, case.work.key)
        before = snapshot(self.directory)
        receipt = creation.submit(self.store, candidate, manager, manager)
        assert receipt == Receipt(case.job, created=False), "Fresh replay"
        assert snapshot(self.directory) == before, "Replay changed history"

    @stateful.rule(slot=admissions)
    def begin(self, slot: int) -> None:
        """Exclude both an unresolved rival and a retained target."""
        case = self.cases[slot]
        occupied = next(
            (v for k, v in self.cases.items() if k // 2 == slot // 2 and v.started),
            None,
        )
        if case.active and occupied is None:
            creation._begin(self.store, case.work, case.job)
            case.started = True
            return
        before = snapshot(self.directory)
        error = (
            m.LedgerReferenceError
            if case.active and occupied and occupied.ready
            else jobs.TransitionError
        )
        with pytest.raises(error):
            creation._begin(self.store, case.work, case.job)
        assert snapshot(self.directory) == before, "Second intent"

    @stateful.rule(slot=admissions)
    def cancel(self, slot: int) -> None:
        """Set a durable cancellation before or after intent."""
        case = self.cases[slot]
        if case.active:
            with self.store.transaction():
                self.store.request_cancel(case.job.job)
            case.cancelled = True

    @stateful.rule(slot=admissions, stale=st.booleans())
    def complete(self, slot: int, *, stale: bool) -> None:
        """Authorize observation only for a matching open attempt."""
        case = self.cases[slot]
        work = case.work
        if stale:
            owner = dc.replace(work.owner, invocation="0" * 32)
            work = dc.replace(work, owner=owner)
        samples = (views._ORIGIN, case.sample, case.sample)
        source = mock.Mock(observe=mock.AsyncMock(return_value=samples))
        if all((case.active, case.started, not stale)):
            target = asyncio.run(self.worker.complete(work, source))
            source.observe.assert_awaited_once_with(work.owner)
            assert target.request == work.creation, "Substituted target"
            case.ready = True
            return
        before = snapshot(self.directory)
        with pytest.raises(jobs.TransitionError):
            asyncio.run(self.worker.complete(work, source))
        source.observe.assert_not_called()
        assert snapshot(self.directory) == before, "Unauthorized completion"

    @stateful.rule(slot=admissions)
    def finalize(self, slot: int) -> None:
        """Record one verified stop or its exact replay until pruning."""
        case = self.cases[slot]
        owner = case.work.owner
        stop = Stop("success", "0", case.job.job.value.hex()[:32])
        result = supervision.finalize(
            self.store, owner.attempt, owner.invocation or "", stop
        )
        assert result is not case.pruned, "Wrong stop receipt"
        case.stopped = True

    @stateful.rule(slot=admissions)
    def prune(self, slot: int) -> None:
        """Retain interrupted intents even after a confirmed service stop."""
        case = self.cases[slot]
        terminal = case.ready or (case.cancelled and not case.started)
        expected = case.stopped and terminal and not case.pruned
        assert lifecycle.prune(self.store, case.job.job) == expected, "Unsafe pruning"
        case.pruned |= expected

    @stateful.invariant()
    def verify(self) -> None:
        """Match every retained identity, inventory link and attempt count."""
        for case in self.cases.values():
            self._verify_case(case)

    def _verify_case(self, case: _Case) -> None:
        """Check model facts against both history and retained evidence."""
        job = case.job.job
        if case.pruned:
            assert self.store.control(job) == "pruned", "Lost tombstone"
        else:
            run = history.recover(self.store, job)
            assert len(run.attempts) == int(case.started), "Attempt count"
            if case.started:
                step = m.Digest.of(b"environment.create" + job.value)
                attempt = m.Digest.of(step.value + case.work.key.value)
                assert run.attempts[0].intent.attempt == attempt, "Foreign intent"
            assert (run.state is jobs.State.SUCCEEDED) == case.ready, "Success"
            assert len(self.store.events(job)) == case.started + case.ready, "Events"
            assert lifecycle.unresolved(run) == (case.started and not case.ready), (
                "Intent"
            )
        if not case.ready:
            with pytest.raises(m.LedgerReferenceError):
                readiness.read(self.store, job)
            return
        before = snapshot(self.directory)
        target = readiness.read(self.store, job)
        assert snapshot(self.directory) == before, "Read changed retained state"
        expected = bootstrap.confirm_agreement(
            case.work.creation, views._ORIGIN, case.sample, case.sample
        )
        assert target == expected, "Wrong identity"
        env = case.job.environment
        resource = m.Inventory(m.Digest.of(identity_codec.encode(expected)), env)
        assert self.store.owned(m.Inventory, env) == (resource,), "Lost inventory"


def test_sequences() -> None:
    """Vary admission, replay, cancellation, completion and retention ordering."""
    stateful.run_state_machine_as_test(
        CreationMachine,
        settings=settings(max_examples=30, stateful_step_count=16, deadline=None),
    )


def test_required_paths() -> None:
    """Force success, pruning and an unresolved competitor without random chance."""
    machine = CreationMachine()
    try:
        first, rival, other = (machine.admit(i) for i in range(3))
        machine.complete(first, stale=False)
        machine.begin(first)
        machine.begin(rival)
        machine.complete(first, stale=True)
        machine.complete(first, stale=False)
        machine.verify()
        machine.finalize(first)
        machine.prune(first)
        machine.replay(first)
        machine.begin(rival)
        machine.begin(other)
        machine.cancel(other)
        machine.complete(other, stale=False)
        machine.finalize(other)
        machine.prune(other)
        machine.verify()
    finally:
        machine.teardown()
