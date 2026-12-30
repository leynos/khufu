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

from khufu.adapters.ledger import ledger, read_ledger
from khufu.application import jobs as service
from khufu.domain import jobs as j
from khufu.domain.ledger import Digest, EventKind
from tests.job_fixture import FIRST, JOB, STEP, enqueue, observed
from tests.job_oracle import predict

_SCENARIOS = (
    j.State.CANCELLED,
    j.State.TIMED_OUT,
    j.State.SUCCEEDED,
    j.State.FAILED,
    *j.Result,
)
_REQUIRED = {
    "enqueue",
    "running",
    "cancelled",
    "timed_out",
    "succeeded",
    "failed",
    "interrupted",
    "reconciling",
    "intent",
    "outcome",
    "terminal rejection",
    "permitted retry",
    "refused retry",
    "SUCCESS",
    "FAILURE",
    "ABSENT",
    "AMBIGUOUS",
}


class LedgerMachine(RuleBasedStateMachine):
    """Provide one private SQLite ledger for each generated history."""

    def __init__(self) -> None:
        """Reserve a separate root for optional deterministic prefixes."""
        super().__init__()
        self.resources = contextlib.ExitStack()
        self.root = Path(self.resources.enter_context(tempfile.TemporaryDirectory()))
        self.directory = self.root / "random"
        self.store = self.resources.enter_context(ledger(self.directory))

    def teardown(self) -> None:
        """Close the ledger before removing the example directory."""
        try:
            self.resources.close()
        finally:
            super().teardown()


class JobMachine(LedgerMachine):
    """Check legal and rejected histories using the actual transaction port."""

    def __init__(self) -> None:
        """Open an independent private ledger for each generated example."""
        super().__init__()
        self.expected = j.Run()
        self.accepted: list[j.Change] = []

    @initialize(schedule=st.permutations(_SCENARIOS), identity=st.integers(1, 255))
    def queue(self, schedule: list[j.State | j.Result], identity: int) -> None:
        """Generate all required branches before arbitrary single-step histories."""
        random_store = self.store
        seen: set[str] = set()
        for index, scenario in enumerate(schedule):
            with ledger(self.root / str(index)) as self.store:
                self._begin()
                seen.add("enqueue")
                self.job_edge(j.State.RUNNING)
                if isinstance(scenario, j.State):
                    self._finish(scenario, seen)
                else:
                    self._recover(scenario, identity, seen)
                seen.update(
                    item.value for item in self.accepted if isinstance(item, j.State)
                )
        assert seen >= _REQUIRED, "Required generated categories were not exercised"
        self.store = random_store
        self._begin()

    def _begin(self) -> None:
        """Start a new independent graph for the generated prefix or suffix."""
        self.accepted.clear()
        self.expected = j.Run()
        enqueue(self.store)
        self.check_history()

    def _finish(self, terminal: j.State, seen: set[str]) -> None:
        """Generate a terminal edge and verify that the job stays closed."""
        self.job_edge(terminal)
        self.job_edge(j.State.RUNNING)
        assert self.accepted == [j.State.RUNNING, terminal], "Terminal restarted"
        seen.add("terminal rejection")

    def _recover(self, result: j.Result, identity: int, seen: set[str]) -> None:
        """Observe a lost attempt and classify permission for a fresh attempt."""
        self.record_intent(0)
        self.job_edge(j.State.INTERRUPTED)
        self.job_edge(j.State.RECONCILING)
        self.observe(result, use_current=True)
        assert self.accepted[1] == FIRST, "Intent was not accepted"
        assert self.accepted[-1] == observed(result), "Observation ignored"
        seen.update(("intent", "outcome", result.name))
        self.job_edge(j.State.RUNNING)
        self.retry()
        retry = j.RetryRequest(STEP, FIRST.attempt)
        permitted = retry in self.accepted
        assert permitted == (result is j.Result.FAILURE), "Retry policy bypassed"
        seen.add("permitted retry" if permitted else "refused retry")
        self.record_intent(identity)
        expected_count = 2 if result in {j.Result.ABSENT, j.Result.FAILURE} else 1
        assert len(self.expected.attempts) == expected_count, "Attempt count changed"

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
        current = self.expected.attempts[-1] if self.expected.attempts else None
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
        expected = predict(self.expected, change)
        if expected is None:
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


def test_machine() -> None:
    """Explore generated event sequences through the real ledger."""
    run_state_machine_as_test(
        JobMachine,
        settings=settings(max_examples=30, stateful_step_count=22, deadline=None),
    )


def test_maximum_identity_prefix() -> None:
    """Check all branches at the largest identity before the next job starts."""
    machine = JobMachine()
    try:
        schedule = list(reversed(_SCENARIOS))
        machine.queue(schedule, 255)
        retry = machine.root / str(schedule.index(j.Result.FAILURE))
        with read_ledger(retry) as persisted:
            expected = dc.replace(FIRST, attempt=Digest.of(b"\xff"))
            assert persisted.history(JOB)[-1] == expected, "Maximum retry identity lost"
            assert service.recover(persisted, JOB).attempts[-1].intent == expected, (
                "Replay diverged"
            )
        with read_ledger(machine.root / "random") as fresh:
            assert service.recover(fresh, JOB) == j.Run(), "Fresh job was not queued"
    finally:
        machine.teardown()
