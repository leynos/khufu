"""Independent diagram checks for the pure transition relation."""

import pytest

from khufu.domain.job_transitions import transition
from khufu.domain.jobs import Run, State, TransitionError


@pytest.mark.parametrize("source", list(State))
def test_diagram(source: State) -> None:
    """Check all 81 combinations against Figure 3."""
    allowed = {
        "queued": {"running", "cancelled", "interrupted"},
        "running": {"succeeded", "cancelled", "timed_out", "failed", "interrupted"},
        "interrupted": {"reconciling"},
        "reconciling": {"running", "failed", "indeterminate"},
    }
    run = Run(source)
    for target in State:
        if target.value in allowed.get(source.value, set()):
            assert transition(run, target).state is target, "Legal edge rejected"
        else:
            with pytest.raises(TransitionError, match="illegal_transition"):
                transition(run, target)
