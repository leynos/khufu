"""Model scoped idempotency independently of the persistence service.

Drive khufu.application.submission across generated histories and job states.
"""

import contextlib
import sqlite3
import tempfile
from pathlib import Path

import hypothesis.stateful as hs
import pytest
from hypothesis import settings
from hypothesis import strategies as st

from khufu.adapters.ledger import ledger
from khufu.application.jobs import advance, recover
from khufu.application.ledger import append
from khufu.application.submission import submit
from khufu.domain import ledger as m
from khufu.domain.jobs import State
from khufu.domain.submission import Manager, Receipt, Refusal, Request
from tests.submission_fixture import snapshot

_ROUTES = {
    State.QUEUED: (),
    State.RUNNING: (State.RUNNING,),
    State.INTERRUPTED: (State.INTERRUPTED,),
    State.RECONCILING: (State.INTERRUPTED, State.RECONCILING),
    State.INDETERMINATE: (State.INTERRUPTED, State.RECONCILING, State.INDETERMINATE),
    State.SUCCEEDED: (State.RUNNING, State.SUCCEEDED),
    State.FAILED: (State.RUNNING, State.FAILED),
    State.CANCELLED: (State.CANCELLED,),
    State.TIMED_OUT: (State.RUNNING, State.TIMED_OUT),
}


class Submissions(hs.RuleBasedStateMachine):
    """Compare every operation to a finite independent scoped map."""

    def __init__(self) -> None:
        """Reserve a fresh real file for each generated sequence."""
        super().__init__()
        self.stack = contextlib.ExitStack()
        self.path = Path(self.stack.enter_context(tempfile.TemporaryDirectory()))
        self.store = self.stack.enter_context(ledger(self.path))
        self.model: dict[tuple[bytes, bytes, bytes], tuple[bytes, bytes]] = {}
        self.states: dict[m.Digest, State] = {}

    @hs.initialize(seed=st.binary(max_size=10), order=st.permutations(tuple(State)))
    def prepare(self, seed: bytes, order: list[State]) -> None:
        """Generate two independent environments with shared plan digests."""
        self.envs = [m.Digest.of(seed + b"env" + bytes([i])) for i in range(2)]
        self.plans = [m.Digest.of(seed + b"plan" + bytes([i])) for i in range(2)]
        for env in self.envs:
            append(
                self.store,
                m.Environment(env),
                *(m.Plan(plan, env) for plan in self.plans),
            )

        # Every generated history must replay each state before random interleaving.
        for state in order:
            self.progress(state)
        observed = {recover(self.store, job).state for job in self.states}
        assert observed == set(State), "Generated history missed a job state"

    @hs.rule(
        env=st.integers(0, 1),
        operation=st.sampled_from(["run", "environment"]),
        key=st.binary(max_size=2),
        plan=st.integers(0, 1),
    )
    def reserve(self, env: int, operation: str, key: bytes, plan: int) -> None:
        """Submit within and across canonical operation scopes."""
        target = m.Plan(self.plans[plan], self.envs[env])
        request = Request(target, (operation, "create"), m.Digest.of(key))
        self.apply_request(request)
        self.apply_request(request)
        replacement = m.Plan(self.plans[1 - plan], self.envs[env])
        self.apply_request(Request(replacement, request.operation, request.key))

    def apply_request(self, request: Request) -> None:
        """Compare a new mapping, exact repeat or conflicting digest."""
        env = request.plan.environment
        scope = m.Digest.of(".".join(request.operation).encode())
        index = (env.value, scope.value, request.key.value)
        expected = self.model.get(index)
        manager = Manager(env, 1000)
        before = snapshot(self.path)
        result = submit(self.store, request, manager, manager)
        if expected is None:
            assert isinstance(result, Receipt), "First reservation refused"
            assert result.created, "New scope mistaken for replay"
            self.model[index] = (result.job.job.value, request.plan.plan.value)
            self.states[result.job.job] = State.QUEUED
        else:
            assert snapshot(self.path) == before, "Repeated request wrote state"
            if expected[1] == request.plan.plan.value:
                assert isinstance(result, Receipt), "Matching plan conflicted"
                assert result.job.job.value == expected[0], "Different job returned"
                assert not result.created, "Unexpected duplicate"
            else:
                assert result is Refusal.IDEMPOTENCY_CONFLICT, "Wrong conflict"
        self.check_map()

    @hs.rule(state=st.sampled_from(list(State)))
    def progress(self, state: State) -> None:
        """Visit a job state without allowing retries to reset it."""
        self.reserve(0, "run", state.value.encode(), 0)
        job = next(
            key
            for key in self.states
            if key.value
            == self.model[
                self.envs[0].value,
                m.Digest.of(b"run.create").value,
                m.Digest.of(state.value.encode()).value,
            ][0]
        )
        if self.states[job] is State.QUEUED:
            for edge in _ROUTES[state]:
                advance(self.store, job, edge)
            self.states[job] = state
        self.reserve(0, "run", state.value.encode(), 0)
        assert recover(self.store, job).state is state, "Replay changed job status"

    @hs.invariant()
    def check_map(self) -> None:
        """Check exact counts and references against an independent SQL reader."""
        with contextlib.closing(sqlite3.connect(self.path / "ledger.db")) as db:
            rows = db.execute(
                "SELECT i.environment,i.scope,i.key,i.job,j.plan "
                "FROM idempotency i JOIN jobs j USING(job)"
            )
            actual = {
                (env, scope, key): (job, plan) for env, scope, key, job, plan in rows
            }
            assert actual == self.model, "Scoped map diverged"
            jobs = set(db.execute("SELECT job,plan,environment FROM jobs"))
            expected = {
                (job, plan, env) for (env, _, _), (job, plan) in self.model.items()
            }
            assert len(jobs) == len(self.model), "Orphan or reused job"
            assert jobs == expected, "Wrong job environment or frozen plan"
        for job, state in self.states.items():
            assert recover(self.store, job).state is state, "Job state changed"

    def teardown(self) -> None:
        """Close the observer and release only this example's directory."""
        self.stack.close()
        super().teardown()


def test_sequences() -> None:
    """Exercise arbitrary interleavings within a bounded SQLite budget."""
    hs.run_state_machine_as_test(
        Submissions,
        settings=settings(max_examples=15, stateful_step_count=8, deadline=None),
    )


def test_incomplete_history() -> None:
    """A missing terminal state must fail the generated coverage assertion."""
    machine = Submissions()
    incomplete = [state for state in State if state is not State.TIMED_OUT]
    try:
        with pytest.raises(
            AssertionError, match="Generated history missed a job state"
        ):
            machine.prepare(b"missing", incomplete)
    finally:
        machine.teardown()
