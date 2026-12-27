"""Generate interruption sequences against an independent service oracle."""

import itertools

import pytest
from hypothesis import given
from hypothesis import strategies as st
from hypothesis.stateful import (
    RuleBasedStateMachine,
    invariant,
    rule,
    run_state_machine_as_test,
)

from khufu.domain.ledger import Digest
from khufu.domain.supervision import Attempt, Observation, Stop, Verdict, Worker

_TASK = Attempt(Digest(b"ghillie"), 9999)
_ID = "c" * 32
_CASES = tuple(itertools.product(("active", "inactive", "absent"), (_ID, "", "f" * 32)))
_STOPS = (None, Stop("success", "0"), Stop("exit-code", "7"), Stop(None, None))


@pytest.mark.parametrize(("state", "identity"), _CASES)
@given(sequence=st.lists(st.sampled_from(_STOPS), min_size=1, max_size=8))
def test_recovery(state: str, identity: str, sequence: list[Stop | None]) -> None:
    """Every identity and load class runs even under a minimal example budget."""
    load = "not-found" if state == "absent" else "loaded"
    seen = Observation(load, state, "success", identity)
    assert seen.matches(_ID) == (load == "loaded" and identity == _ID), (
        "Incorrect identity"
    )
    outcomes: dict[Stop | None, Verdict] = {
        Stop("success", "0"): Verdict.COMPLETE,
        Stop("exit-code", "7"): Verdict.STOPPED,
    }
    for stop in sequence:
        worker = Worker(_TASK, _ID, stop)
        if state != "absent" and identity != _ID:
            expected = Verdict.ORPHAN
        elif state == "active" and stop is None:
            expected = Verdict.LIVE
        else:
            expected = outcomes.get(stop, Verdict.UNKNOWN)
        assert worker.classify(seen) is expected, "Classified an unverified outcome"
        assert worker.classify(None) is Verdict.UNKNOWN, "Missing manager adopted"


@pytest.mark.parametrize("number", [0, -1, 10000, True])
def test_attempt_bounds(number: int) -> None:
    """Refuse invalid suffixes before building argv."""
    with pytest.raises(ValueError, match="invalid worker attempt"):
        Attempt(_TASK.job, number)


_RESULT_CLASSES = ("success", "exit-code", "signal", "timeout", "resources", "")


class Lifecycle(RuleBasedStateMachine):
    """Observe successive starts, interruptions and stale observations."""

    def __init__(self) -> None:
        """Begin in the committed but unconfirmed window."""
        super().__init__()
        self.worker = Worker(_TASK)
        self.seen: Observation | None = None

    @rule(denied=st.booleans())
    def start(self, *, denied: bool) -> None:
        """Generate a fresh launch or explicit refusal."""
        self.worker = Worker(_TASK, None if denied else _ID, denied=denied)

    @rule(state=st.sampled_from(_CASES), result=st.sampled_from(_RESULT_CLASSES))
    def observe(self, state: tuple[str, str], result: str) -> None:
        """Lose the unit, see a foreign invocation or confirm the worker."""
        status, identity = state
        load = "not-found" if status == "absent" else "loaded"
        self.seen = Observation(load, status, result, identity)

    @rule(stop=st.sampled_from(_STOPS))
    def interrupt(self, stop: Stop | None) -> None:
        """Allow lost finalization and a disconnected observer."""
        if self.worker.invocation:
            self.worker = Worker(_TASK, _ID, stop)
        self.seen = None

    @invariant()
    def ownership(self) -> None:
        """Reject live claims from a missing manager or stale identity."""
        result = self.worker.classify(self.seen)
        if result is Verdict.LIVE:
            assert self.seen == Observation("loaded", "active", "success", _ID), (
                "Foreign service"
            )
            assert self.worker.invocation == _ID, "Missing worker identity"
        if self.worker.denied and getattr(self.seen, "load", None) == "not-found":
            assert result is Verdict.DENIED, "Forgot start failure"


def test_lifecycle() -> None:
    """Run generated supervision sequences through the ownership invariant."""
    run_state_machine_as_test(Lifecycle)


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
    assert machine.worker.classify(machine.seen) is Verdict.ORPHAN, (
        "Reused a stale identity"
    )


def test_required_classes() -> None:
    """Reach every required class even when the generated budget is small."""
    machine = Lifecycle()
    reached = set()
    for denied in (False, True):
        for result in _RESULT_CLASSES:
            for status in ("active", "inactive", "absent", "failed"):
                for identity in (_ID, "f" * 32, ""):
                    machine.start(denied=denied)
                    machine.observe((status, identity), result)
                    machine.ownership()
                    assert machine.seen, "Manager observation skipped"
                    assert machine.seen.result == result, "Result ignored"
                    verdict = machine.worker.classify(machine.seen)
                    reached.add(verdict)
                    if status == "active" and result != "success":
                        assert verdict is not Verdict.LIVE, "Failed service adopted"
                    for event in _STOPS:
                        machine.interrupt(event)
                        machine.ownership()
                        reached.add(machine.worker.classify(machine.seen))
                        machine.observe(("absent", ""), result)
                        reached.add(machine.worker.classify(machine.seen))
    assert reached == set(Verdict), "Recovery category never reached"
