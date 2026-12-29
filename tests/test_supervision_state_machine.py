"""Generate interruption sequences against an independent service oracle."""

import itertools

import pytest
from hypothesis import given, stateful
from hypothesis import strategies as st

from khufu.domain import supervision
from khufu.domain.ledger import Digest
from khufu.domain.supervision import (
    Activity,
    Attempt,
    Load,
    Observation,
    Outcome,
    Stop,
    Verdict,
    Worker,
)

_TASK = Attempt(Digest(b"ghillie"), 9999)
_ID = "c" * 32
_CASES = tuple(
    itertools.product(("active", "inactive", "absent", "failed"), (_ID, "", "f" * 32))
)
_RESULT_CLASSES = (*sorted(supervision._RESULTS), "")
_STOPS = (
    None,
    Stop(None, None),
    Stop("success", "7"),
    Stop("success", "255"),
    *(
        Stop(result, "0" if result == "success" else "7")
        for result in sorted(supervision._RESULTS)
    ),
)


_OUTCOMES: dict[Stop | None, Verdict] = {
    Stop("success", "0"): Verdict.COMPLETE,
    **{
        stop: Verdict.STOPPED for stop in _STOPS if stop and stop.status in {"7", "255"}
    },
}


def _sample(state: str, result: str, identity: str) -> Observation:
    """Map the independent generator vocabulary to a manager observation.

    Returns
    -------
    Observation
        An absent service has no active process.
    """
    load = Load.ABSENT if state == "absent" else Load.PRESENT
    activity = Activity.IDLE if load is Load.ABSENT else Activity(state)
    return Observation(load, activity, Outcome(result), identity)


@pytest.mark.parametrize(("state", "identity"), _CASES)
@given(sequence=st.lists(st.sampled_from(_STOPS), min_size=1, max_size=8))
def test_recovery(state: str, identity: str, sequence: list[Stop | None]) -> None:
    """Every identity and load class runs even under a minimal example budget."""
    load = "not-found" if state == "absent" else "loaded"
    seen = _sample(state, "success", identity)
    owned = load == "loaded" and identity == _ID
    assert seen.matches(_ID) == owned, "Incorrect identity"
    for stop in sequence:
        worker = Worker(_TASK, _ID, stop)
        if state != "absent" and identity != _ID:
            expected = Verdict.ORPHAN
        elif state == "active" and stop is None:
            expected = Verdict.LIVE
        else:
            expected = _OUTCOMES.get(stop, Verdict.UNKNOWN)
        assert worker.classify(seen) is expected, "Classified an unverified outcome"
        assert worker.classify(None) is Verdict.UNKNOWN, "Missing manager adopted"


@pytest.mark.parametrize("number", [0, -1, 10000, True])
def test_attempt_bounds(number: int) -> None:
    """Refuse invalid suffixes before building argv."""
    with pytest.raises(ValueError, match="invalid worker attempt"):
        Attempt(_TASK.job, number)


class Lifecycle(stateful.RuleBasedStateMachine):
    """Observe successive starts, interruptions and stale observations."""

    def __init__(self) -> None:
        """Begin in the committed but unconfirmed window."""
        super().__init__()
        self.worker = Worker(_TASK)
        self.seen: Observation | None = None

    @stateful.initialize(
        cases=st.permutations(_CASES),
        results=st.permutations(_RESULT_CLASSES),
        stops=st.permutations(_STOPS),
    )
    def exercise(
        self, cases: list[tuple[str, str]], results: list[str], stops: list[Stop | None]
    ) -> None:
        """Require complete histories even with a single generated example."""
        self.start(denied=False)
        observations = set()
        reached = set()
        for case in cases:
            self.observe(case, "success")
            self.ownership()
            assert self.seen, "Manager observation skipped"
            state = "absent" if self.seen.load is Load.ABSENT else self.seen.active
            observations.add((state, self.seen.invocation))
            reached.add(self.worker.classify(self.seen))
        assert observations == set(
            itertools.product(
                ("active", "inactive", "absent", "failed"), (_ID, "", "f" * 32)
            )
        ), "Missing generated identity or state"
        reported = set()
        for result in results:
            self.observe(("active", _ID), result)
            reported.add(self.seen.result if self.seen else "")
            live = self.worker.classify(self.seen) is Verdict.LIVE
            assert live == (result == "success"), "Incorrect live result"
        assert reported == supervision._RESULTS | {""}, "Missing generated result"
        interrupted = set()
        for stop in stops:
            self.interrupt(stop)
            interrupted.add(self.worker.stop)
            assert self.worker.classify(self.seen) is Verdict.UNKNOWN, (
                "Manager loss ignored"
            )
            self.observe(("absent", ""), "success")
            reached.add(self.worker.classify(self.seen))
        assert None in interrupted, "Missing generated lost finalizer"
        assert Stop(None, None) in interrupted, "Missing generated partial event"
        assert {stop.result for stop in interrupted if stop} == supervision._RESULTS | {
            None
        }, "Missing generated interruption"
        self.start(denied=True)
        self.observe(("absent", ""), "success")
        reached.add(self.worker.classify(self.seen))
        assert reached == set(Verdict), "Recovery category never reached"

    @stateful.rule(denied=st.booleans())
    def start(self, *, denied: bool) -> None:
        """Generate a fresh launch or explicit refusal."""
        self.worker = Worker(_TASK, None if denied else _ID, denied=denied)

    @stateful.rule(
        state=st.sampled_from(_CASES), result=st.sampled_from(_RESULT_CLASSES)
    )
    def observe(self, state: tuple[str, str], result: str) -> None:
        """Lose the unit, see a foreign invocation or confirm the worker."""
        status, identity = state
        self.seen = _sample(status, result, identity) if result else None

    @stateful.rule(stop=st.sampled_from(_STOPS))
    def interrupt(self, stop: Stop | None) -> None:
        """Allow lost finalization and a disconnected observer."""
        if self.worker.invocation:
            self.worker = Worker(_TASK, _ID, stop)
        self.seen = None

    @stateful.invariant()
    def ownership(self) -> None:
        """Reject live claims from a missing manager or stale identity."""
        result = self.worker.classify(self.seen)
        if result is Verdict.LIVE:
            expected = Observation(Load.PRESENT, Activity.RUNNING, Outcome.SUCCESS, _ID)
            assert self.seen == expected, "Foreign service"
            assert self.worker.invocation == _ID, "Missing worker identity"
        if not self.worker.denied or not self.seen:
            return
        if self.seen.load is Load.ABSENT:
            assert result is Verdict.DENIED, "Forgot start failure"


def test_lifecycle() -> None:
    """Run generated supervision sequences through the ownership invariant."""
    stateful.run_state_machine_as_test(Lifecycle)


def test_disconnected_worker() -> None:
    """Exercise an interrupted service followed by a stale identity."""
    machine = Lifecycle()
    machine.start(denied=False)
    machine.observe(("active", _ID), "success")
    machine.ownership()
    machine.interrupt(Stop("exit-code", "7"))
    machine.ownership()
    machine.observe(("active", "f" * 32), "success")
    machine.ownership()
    verdict = machine.worker.classify(machine.seen)
    assert verdict is Verdict.ORPHAN, "Reused a stale identity"


@pytest.mark.parametrize("missing", ["failed", "signal", "stop"])
def test_required_classes(missing: str) -> None:
    """Prove that losing a single generated category breaks the obligation."""
    cases = [case for case in _CASES if case[0] != missing]
    results = [result for result in _RESULT_CLASSES if result != missing]
    stops = list(_STOPS[1:] if missing == "stop" else _STOPS)
    with pytest.raises(AssertionError, match="Missing generated"):
        Lifecycle().exercise(cases, results, stops)


@pytest.mark.parametrize("status", ["7", "255"])
def test_nonzero_success(status: str) -> None:
    """A manager success cannot mask an unsuccessful process exit."""
    seen = Observation(Load.PRESENT, Activity.IDLE, Outcome.SUCCESS, _ID)
    worker = Worker(_TASK, _ID, Stop("success", status))
    assert worker.classify(seen) is Verdict.STOPPED, "Accepted a nonzero exit"


def test_zero_identity() -> None:
    """Two copies of the null invocation cannot establish ownership."""
    null = "0" * 32
    assert supervision.valid_invocation(null) is False, "Accepted null identity"


def test_null_owner() -> None:
    """Reject loaded services whose receipt and manager both lack an identity."""
    null = "0" * 32
    seen = Observation(Load.PRESENT, Activity.RUNNING, Outcome.SUCCESS, null)
    assert Worker(_TASK, null).classify(seen) is Verdict.ORPHAN, "Adopted null owner"


@pytest.mark.parametrize(
    ("result", "status", "expected"),
    [("bogus", "0", (None, "0")), ("success", "bad status!", ("success", None))],
)
def test_invalid_stop(
    result: str, status: str, expected: tuple[str | None, str | None]
) -> None:
    """Discard only the invalid part of a finalizer observation."""
    stop = Stop(result, status)
    assert (stop.result, stop.status) == expected, "Stored an invalid stop field"
