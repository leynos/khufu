"""Real process exits and independently reopened SQLite histories."""

import asyncio
import dataclasses as dc
import sys
import typing as typ

import pytest
from cuprum import Program, ProgramCatalogue, ProjectSettings, scoped, sh
from pytest_bdd import given, scenario, then, when

from khufu.adapters.ledger import ledger
from khufu.application.jobs import advance, recover
from khufu.domain import jobs as j
from khufu.domain.job_transitions import transition
from khufu.domain.ledger import Digest, EventKind
from tests.job_fixture import FIRST, JOB, STEP, enqueue, observed

if typ.TYPE_CHECKING:
    from pathlib import Path

    from khufu.ports.ledger import Ledger


_PYTHON = Program(sys.executable)
_WORKER_CATALOGUE = ProgramCatalogue(
    projects=[ProjectSettings("job-interruption", (_PYTHON,), (), ())]
)


def _interrupt(path: Path, point: str) -> int:
    """Run the test worker with the current interpreter.

    Returns
    -------
    int
        Exact worker exit code.
    """
    with scoped(allowlist=frozenset({_PYTHON})):
        command = sh.make(_PYTHON, catalogue=_WORKER_CATALOGUE)(
            "-m", "tests.job_interruption", str(path), point
        )
        result = asyncio.run(asyncio.wait_for(command.run(), timeout=20))
    return result.exit_code


@pytest.mark.parametrize(
    "case",
    [
        ("before", 21, j.Result.ABSENT, j.Phase.PENDING),
        ("after", 22, j.Result.SUCCESS, j.Phase.OUTCOME_RECORDED),
        ("during", 23, j.Result.AMBIGUOUS, j.Phase.INDETERMINATE),
    ],
)
def test_process_exit(tmp_path: Path, case: tuple[str, int, j.Result, j.Phase]) -> None:
    """Reconcile only after an observer classifies an uncertain attempt."""
    point, code, result, phase = case
    with ledger(tmp_path) as store:
        enqueue(store)
        advance(store, JOB, j.State.RUNNING)
    assert _interrupt(tmp_path, point) == code, "Missed worker boundary"
    assert (tmp_path / "effect").exists() == (point != "before"), "Wrong side effect"
    with ledger(tmp_path) as reader:
        assert reader.history(JOB) == (j.State.RUNNING, FIRST), (
            "Partial transition leaked"
        )
        assert [e.kind for e in reader.events(JOB)] == [EventKind.INTENT], "Lost intent"
        live = recover(reader, JOB)
        assert live.state is j.State.RUNNING, "Reader inferred worker death"
        assert live.attempts[0].phase is j.Phase.INTENT_RECORDED, "Intent changed"
        advance(reader, JOB, j.State.INTERRUPTED)
    with ledger(tmp_path) as reader:
        interrupted = recover(reader, JOB)
        assert interrupted.attempts[0].phase is j.Phase.NEEDS_RECONCILIATION, (
            "Skipped observation"
        )
        advance(reader, JOB, j.State.RECONCILING)
        with pytest.raises(j.TransitionError):
            advance(reader, JOB, j.State.RUNNING)
        state = advance(reader, JOB, observed(result))
        assert state.attempts[0].phase is phase, "Wrong recovery decision"
    with ledger(tmp_path) as reopened:
        assert recover(reopened, JOB) == state, "Replay diverged"


def test_rejected_outcomes(tmp_path: Path) -> None:
    """Match both identities and reject results without a preceding intent."""
    with ledger(tmp_path) as store:
        enqueue(store)
        advance(store, JOB, j.State.RUNNING)
        result = observed(j.Result.SUCCESS)
        with pytest.raises(j.TransitionError):
            advance(store, JOB, result)
        advance(store, JOB, FIRST)
        for field in ("step", "attempt"):
            with pytest.raises(j.TransitionError):
                advance(store, JOB, dc.replace(result, **{field: Digest.of(b"wrong")}))
        assert store.history(JOB) == (j.State.RUNNING, FIRST), (
            "Rejected change persisted"
        )


@pytest.mark.parametrize(
    ("retry", "recovery"),
    [(j.Retry.NEVER, j.Recovery.OBSERVE), (j.Retry.SAFE, j.Recovery.NO_REPLAY)],
)
def test_no_replay(retry: j.Retry, recovery: j.Recovery) -> None:
    """An absent effect alone never overrides a refusal to replay."""
    intent = dc.replace(FIRST, retry=retry, recovery=recovery)
    run = j.Run(j.State.RUNNING)
    for action in (
        intent,
        j.State.INTERRUPTED,
        j.State.RECONCILING,
        observed(j.Result.ABSENT),
    ):
        run = transition(run, action)
    assert run.state is j.State.INDETERMINATE, "Unsafe retry allowed"


def test_retry() -> None:
    """Require a retryable failure and a fresh attempt ID."""
    run = transition(j.Run(j.State.RUNNING), FIRST)
    failed = transition(run, observed(j.Result.FAILURE))
    pending = transition(failed, j.RetryRequest(STEP, FIRST.attempt))
    with pytest.raises(j.TransitionError):
        transition(pending, FIRST)
    second = dc.replace(FIRST, attempt=Digest.of(b"second"))
    resumed = transition(pending, second)
    assert resumed.attempts[-1].intent == second, "New identity not retained"


def test_mismatched_owner(tmp_path: Path) -> None:
    """Roll back an event whose step belongs to another job."""
    from khufu.application.ledger import append
    from khufu.domain.ledger import Environment, Job, LedgerError, Plan

    with ledger(tmp_path) as store:
        enqueue(store)
        env, plan, other = map(Digest.of, (b"alternate", b"plan", b"other"))
        append(store, Environment(env), Plan(plan, env), Job(other, plan, env))
        advance(store, other, j.State.RUNNING)
        with pytest.raises(LedgerError, match="unrelated ledger step"):
            advance(store, other, FIRST)
        assert not store.events(JOB), "Foreign step modified"
        assert store.history(other) == (j.State.RUNNING,), "Foreign intent retained"


@scenario(
    "features/job_reconciliation.feature",
    "An observer cannot determine whether a migration completed",
)
def test_ambiguous_migration() -> None:
    """Exercise the terminal ambiguity policy."""


@given("a migration with a recorded intent and no outcome", target_fixture="uncertain")
def start_migration() -> j.Run:
    """Model the worker entering the migration boundary.

    Returns
    -------
    j.Run
        A running job with no observed result.
    """
    return transition(j.Run(j.State.RUNNING), FIRST)


@when("recovery reports an ambiguous effect", target_fixture="unresolved")
def reconcile_migration(uncertain: j.Run) -> j.Run:
    """Apply the explicit observation to the interrupted attempt.

    Returns
    -------
    j.Run
        Reconciled state.
    """
    interrupted = transition(uncertain, j.State.INTERRUPTED)
    reconciling = transition(interrupted, j.State.RECONCILING)
    return transition(reconciling, observed(j.Result.AMBIGUOUS))


@then("the job is indeterminate and cannot retry")
def confirm_no_retry(unresolved: j.Run) -> None:
    """Require the original evidence to remain intact."""
    assert unresolved.state is j.State.INDETERMINATE, "Uncertainty lost"
    assert unresolved.attempts[0].intent == FIRST, "Intent replaced"
    with pytest.raises(j.TransitionError):
        transition(unresolved, j.RetryRequest(STEP, FIRST.attempt))


def _failed_attempt(store: Ledger, intent: j.Intent) -> None:
    """Commit a failed attempt with the requested policy before testing retry."""
    enqueue(store)
    advance(store, JOB, j.State.RUNNING)
    advance(store, JOB, intent)
    advance(store, JOB, observed(j.Result.FAILURE))


def test_forbidden_retry(tmp_path: Path) -> None:
    """A failed outcome cannot authorize a non-replayable migration."""
    intent = dc.replace(FIRST, retry=j.Retry.NEVER)
    with ledger(tmp_path) as store:
        _failed_attempt(store, intent)
        before = store.history(JOB)
        with pytest.raises(j.TransitionError):
            advance(store, JOB, j.RetryRequest(STEP, intent.attempt))
        assert store.history(JOB) == before, "Refused retry mutated evidence"


def test_unpaired_changes(tmp_path: Path) -> None:
    """The port refuses both autocommit and a history row without its event."""
    from khufu.domain.ledger import LedgerError

    with ledger(tmp_path) as store:
        enqueue(store)
        with pytest.raises(LedgerError, match="transaction required"):
            store.record(JOB, j.State.RUNNING, None)
        assert not store.history(JOB), "Autocommit advanced job"
        advance(store, JOB, j.State.RUNNING)
        with (
            pytest.raises(LedgerError, match="missing ledger event"),
            store.transaction(),
        ):
            store.record(JOB, FIRST, None)
        assert store.history(JOB) == (j.State.RUNNING,), "Unpaired intent persisted"
        assert not store.events(JOB), "Refused intent left an effect"


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("observer", None),
        ("effect", j.Result.SUCCESS),
        ("retry", j.Recovery.OBSERVE),
        ("recovery", j.Retry.NEVER),
        ("result", j.Effect.BUILD),
        ("evidence", b"untyped"),
    ],
)
def test_untyped_declaration(field: str, value: object) -> None:
    """An integer-equivalent enum cannot substitute for a different policy."""
    record = observed(j.Result.SUCCESS) if field in {"result", "evidence"} else FIRST
    with pytest.raises(j.TransitionError, match="illegal_transition"):
        dc.replace(record, **{field: value})


def test_observation_boundaries(tmp_path: Path) -> None:
    """Refuse premature observation and retry, then reject a conflicting result."""
    with ledger(tmp_path) as store:
        enqueue(store)
        advance(store, JOB, j.State.RUNNING)
        advance(store, JOB, FIRST)
        recovery_only = observed(j.Result.ABSENT)
        premature = j.RetryRequest(STEP, FIRST.attempt)
        for change in (recovery_only, premature):
            with pytest.raises(j.TransitionError, match="illegal_transition"):
                advance(store, JOB, change)
        assert store.history(JOB) == (j.State.RUNNING, FIRST), (
            "Unobserved replay permitted"
        )
        success = observed(j.Result.SUCCESS)
        advance(store, JOB, success)
        prefix = JOB.value + STEP.value + FIRST.attempt.value
        fingerprints = [row.event for row in store.events(JOB)]
        assert fingerprints == [
            Digest.of(prefix + b"\x01"),
            Digest.of(prefix + b"\x02"),
        ], "Event identity changed"
        with pytest.raises(j.TransitionError, match="illegal_transition"):
            advance(store, JOB, observed(j.Result.FAILURE))
        assert store.history(JOB)[-1] == success, "Original outcome overwritten"


def test_ambiguous_sibling() -> None:
    """An ambiguous migration also strands concurrent outstanding attempts."""
    second = dc.replace(
        FIRST, step=Digest.of(b"other-step"), attempt=Digest.of(b"other-attempt")
    )
    run = j.Run(j.State.RUNNING)
    for change in (FIRST, second, j.State.INTERRUPTED, j.State.RECONCILING):
        run = transition(run, change)
    final = transition(run, observed(j.Result.AMBIGUOUS))
    primary, sibling = final.attempts
    assert primary.outcome == observed(j.Result.AMBIGUOUS), "Observer evidence lost"
    assert sibling.phase is j.Phase.INDETERMINATE, "Sibling remains replayable"
    assert sibling.intent == second, "Concurrent intent lost"
    assert sibling.outcome is None, "Unobserved outcome fabricated"


@pytest.mark.parametrize(
    "source", ["another job", "another step", "wrong kind", "wrong attempt"]
)
@pytest.mark.parametrize("change", [FIRST, observed(j.Result.SUCCESS)])
def test_unrelated_event(
    tmp_path: Path, source: str, change: j.Intent | j.Observation
) -> None:
    """A port caller cannot classify another step's evidence or swap event kinds."""
    from khufu.application.ledger import append
    from khufu.domain import ledger as m

    other = Digest.of(b"other")
    sibling = Digest.of(b"sibling")
    sources = {
        "another job": other,
        "another step": sibling,
        "wrong kind": STEP,
        "wrong attempt": STEP,
    }
    kinds = (EventKind.INTENT, EventKind.OUTCOME)
    if isinstance(change, j.Observation):
        kinds = (EventKind.OUTCOME, EventKind.INTENT)
    # Keep the fingerprint valid for step and kind mutations so that the SQL
    # association check must independently detect the substituted row.
    attempt = other if source == "wrong attempt" else change.attempt
    event = Digest.of(JOB.value + STEP.value + attempt.value + bytes([kinds[0]]))
    kind = kinds[1] if source == "wrong kind" else kinds[0]
    row = m.Event(event, sources[source], kind)
    with ledger(tmp_path) as store:
        enqueue(store)
        append(
            store,
            m.Environment(other),
            m.Plan(other, other),
            m.Job(other, other, other),
            m.Step(other, other),
            m.Step(sibling, JOB),
            row,
        )
        with (
            pytest.raises(m.LedgerError, match="unrelated ledger event"),
            store.transaction(),
        ):
            store.record(JOB, change, event)
    with ledger(tmp_path) as reader:
        owner = other if source == "another job" else JOB
        assert reader.events(owner) == (row,), "Refusal changed evidence"
        with pytest.raises(m.LedgerError, match="unavailable job history"):
            reader.history(owner)
        assert not reader.history(JOB if owner == other else other), "History leaked"


@pytest.mark.parametrize(
    ("field", "replacement"),
    [
        ("effect", j.Effect.DEPLOY),
        ("observer", Digest.of(b"different")),
        ("retry", j.Retry.NEVER),
        ("recovery", j.Recovery.NO_REPLAY),
    ],
)
def test_retry_substitution(tmp_path: Path, field: str, replacement: object) -> None:
    """A fresh attempt may replace the identity alone after an approved retry."""
    from tests.job_oracle import predict

    with ledger(tmp_path) as store:
        _failed_attempt(store, FIRST)
        pending = advance(store, JOB, j.RetryRequest(STEP, FIRST.attempt))
        assert pending.attempts[-1].phase == j.Phase.PENDING, "Retry not ready"
        before = (store.history(JOB), store.events(JOB))
        fresh = dc.replace(FIRST, attempt=Digest.of(b"fresh"))
        changed = dc.replace(fresh, **{field: replacement})
        assert predict(pending, changed) is None, "Oracle allowed substitution"
        with pytest.raises(j.TransitionError, match="illegal_transition"):
            transition(pending, changed)
        with pytest.raises(j.TransitionError, match="illegal_transition"):
            advance(store, JOB, changed)
        assert (store.history(JOB), store.events(JOB)) == before, (
            "Retry mutated history"
        )
        assert recover(store, JOB) == pending, "Pending projection changed"
        accepted = advance(store, JOB, fresh)
        assert accepted.attempts[-1].intent == fresh, "Valid replacement refused"
