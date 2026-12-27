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

    @rule(state=st.sampled_from(_CASES))
    def observe(self, state: tuple[str, str]) -> None:
        """Lose the unit, see a foreign invocation or confirm the worker."""
        status, identity = state
        load = "not-found" if status == "absent" else "loaded"
        self.seen = Observation(load, status, "success", identity)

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
    machine.observe(("active", _ID))
    machine.ownership()
    machine.interrupt(Stop("exit-code", "7"))
    machine.ownership()
    machine.observe(("active", "f" * 32))
    machine.ownership()
    assert machine.worker.classify(machine.seen) is Verdict.ORPHAN, (
        "Reused a stale identity"
    )
