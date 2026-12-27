"""Generated job histories checked against SQLite and immutable prefixes."""

import contextlib
import dataclasses as dc
import tempfile
from pathlib import Path

import pytest
from hypothesis import settings
from hypothesis import strategies as st
from hypothesis.stateful import (
    RuleBasedStateMachine,
    initialize,
    invariant,
    rule,
    run_state_machine_as_test,
)

from khufu.adapters.ledger import ledger
from khufu.application import jobs as service
from khufu.domain import jobs as j
from khufu.domain.job_transitions import transition
from khufu.domain.ledger import Digest, EventKind
from tests.job_fixture import FIRST, JOB, STEP, enqueue, observed


class JobMachine(RuleBasedStateMachine):
    """Check legal and rejected histories using the actual transaction port."""

    def __init__(self) -> None:
        """Open an independent private ledger for each generated example."""
        super().__init__()
        self.resources = contextlib.ExitStack()
        path = Path(self.resources.enter_context(tempfile.TemporaryDirectory()))
        self.store = self.resources.enter_context(ledger(path))
        self.expected = j.Run()
        self.accepted: list[j.Change] = []

    @initialize()
    def queue(self) -> None:
        """Start in an empty queued graph."""
        enqueue(self.store)

    @rule(target_state=st.sampled_from(list(j.State)))
    def job_edge(self, target_state: j.State) -> None:
        """Attempt arbitrary job edges including cancellation and timeout."""
        self.apply_change(target_state)

    @rule(identity=st.integers(0, 3))
    def record_intent(self, identity: int) -> None:
        """Attempt fresh and repeated intents."""
        key = FIRST.attempt if not identity else Digest.of(bytes([identity]))
        self.apply_change(dc.replace(FIRST, attempt=key))

    @rule(result=st.sampled_from(list(j.Result)), use_current=st.booleans())
    def observe(self, result: j.Result, *, use_current: bool) -> None:
        """Submit observations both for the current attempt and stale identities."""
        current = self.expected.latest(STEP)
        item = observed(result)
        if current and use_current:
            item = dc.replace(item, attempt=current.intent.attempt)
        self.apply_change(item)

    @rule()
    def retry(self) -> None:
        """Repeat a classified retry request against the first attempt."""
        self.apply_change(j.RetryRequest(STEP, FIRST.attempt))

    def apply_change(self, change: j.Change) -> None:
        """Compare full histories on rejection and exact replay on acceptance."""
        before = self.store.events(JOB)
        try:
            expected = transition(self.expected, change)
        except j.TransitionError:
            with pytest.raises(j.TransitionError, match="illegal_transition"):
                service.advance(self.store, JOB, change)
            assert self.store.events(JOB) == before, "Rejected event persisted"
        else:
            assert service.advance(self.store, JOB, change) == expected, (
                "Application diverged"
            )
            self.expected = expected
            self.accepted.append(change)
        self.check_history()

    @invariant()
    def check_history(self) -> None:
        """Retain every intent and match its step in the independent event list."""
        assert self.store.history(JOB) == tuple(self.accepted), "History rewritten"
        assert service.recover(self.store, JOB) == self.expected, "Projection differs"
        events = self.store.events(JOB)
        intents = [item for item in self.accepted if isinstance(item, j.Intent)]
        assert [a.intent for a in self.expected.attempts] == intents, "Attempt lost"
        expected = [
            (x.step, EventKind.INTENT if isinstance(x, j.Intent) else EventKind.OUTCOME)
            for x in self.accepted
            if isinstance(x, j.Intent | j.Observation)
        ]
        assert [(e.step, e.kind) for e in events] == expected, "Effect evidence lost"

    def teardown(self) -> None:
        """Release only this example's database and directory."""
        self.resources.close()
        super().teardown()


def test_machine() -> None:
    """Explore generated event sequences through the real ledger."""
    run_state_machine_as_test(
        JobMachine,
        settings=settings(max_examples=30, stateful_step_count=22, deadline=None),
    )


@pytest.mark.parametrize(
    "terminal",
    [j.State.CANCELLED, j.State.TIMED_OUT, j.State.SUCCEEDED, j.State.FAILED],
)
def test_terminal_rules(terminal: j.State) -> None:
    """Drive the same rules through each ordinary terminal and reject restart."""
    machine = JobMachine()
    try:
        machine.queue()
        machine.job_edge(j.State.RUNNING)
        machine.job_edge(terminal)
        machine.job_edge(j.State.RUNNING)
        assert machine.accepted == [j.State.RUNNING, terminal], "Terminal restarted"
    finally:
        machine.teardown()


@pytest.mark.parametrize("result", list(j.Result))
def test_recovery_rules(result: j.Result) -> None:
    """Require every observation category and both retry decisions to execute."""
    machine = JobMachine()
    try:
        machine.queue()
        machine.job_edge(j.State.RUNNING)
        machine.record_intent(0)
        machine.job_edge(j.State.INTERRUPTED)
        machine.job_edge(j.State.RECONCILING)
        machine.observe(result, use_current=True)
        assert machine.accepted[-1] == observed(result), "Observation ignored"
        machine.job_edge(j.State.RUNNING)
        machine.retry()
        machine.record_intent(1)
        if result is j.Result.AMBIGUOUS:
            assert machine.expected.state is j.State.INDETERMINATE, "Replayed ambiguity"
        retry = j.RetryRequest(STEP, FIRST.attempt)
        assert (retry in machine.accepted) == (result is j.Result.FAILURE), (
            "Retry policy bypassed"
        )
        expected_count = 2 if result in {j.Result.ABSENT, j.Result.FAILURE} else 1
        assert len(machine.expected.attempts) == expected_count, "Attempt count changed"
    finally:
        machine.teardown()
