"""Exercise validation decisions with consumer declarations and frozen plans."""

import dataclasses as dc
from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import strategies as st
from pytest_bdd import given as precondition
from pytest_bdd import scenarios, then, when

from khufu.application.run_results import validation_exit
from khufu.domain import checks as declarations
from khufu.domain.ledger import Digest
from khufu.domain.plans import freeze
from khufu.domain.runs import Observation, Outcome, assess, ready
from khufu.schemas.contract import decode
from khufu.schemas.envelope import Exit
from tests.test_plan_digest import witness

scenarios("features/runs.feature")
_ROOT = Path(__file__).parent / "fixtures/contracts"
_EP = decode((_ROOT / "episodic.toml").read_bytes()).checks.ordered
_GH = decode((_ROOT / "ghillie.toml").read_bytes()).checks.ordered
_GOOD = Observation(endpoints=1, satisfied=True, generation=2, observed=2)


@precondition("a required application check", target_fixture="checks")
def required_check() -> tuple[declarations.Check, ...]:
    """Select the Ghillie declaration.

    Returns
    -------
    tuple[declarations.Check, ...]
        Ghillie check declarations.
    """
    assert _GH, "Missing Ghillie checks"
    assert isinstance(_GH[0], declarations.Check), "Expected typed declaration"
    assert all(item.required for item in _GH), "Expected mandatory checks"
    return _GH


@when("its executable is unavailable", target_fixture="results")
def unavailable(checks: tuple[declarations.Check, ...]) -> dict[str, Outcome]:
    """Omit the executor receipt entirely.

    Returns
    -------
    dict[str, Outcome]
        Results without receipts.
    """
    return assess(checks, {})


@then("the check is blocked and validation fails with exit 8")
def blocked(results: dict[str, Outcome]) -> None:
    """Verify the actual terminal classification."""
    expected = {item.identifier: Outcome.BLOCKED for item in _GH}
    assert results == expected, "Missing executable did not block"
    status = validation_exit(_GH, results)
    assert status == Exit.VALIDATION_FAILED == 8, "Wrong validation exit"


@precondition("a planned workload", target_fixture="expected")
def workload() -> frozenset[str]:
    """Require one matched workload.

    Returns
    -------
    frozenset[str]
        Episodic workload identity.
    """
    return frozenset({"episodic"})


@when("no resources match", target_fixture="decision")
def empty_selection(expected: frozenset[str]) -> bool:
    """Supply an empty observed set.

    Returns
    -------
    bool
        The empty selector decision.
    """
    return ready(expected, {})


@then("readiness is refused")
@then("admission is refused")
def refused(decision: object) -> None:
    """Require an explicit negative result."""
    assert decision is False, "Accepted invalid observations"


@precondition("a frozen plan", target_fixture="digest")
def original() -> Digest:
    """Hash the canonical plan bytes.

    Returns
    -------
    Digest
        The frozen plan identity.
    """
    return Digest.of(freeze(witness()).encoding)


@when("the expected digest differs", target_fixture="decision")
def stale(digest: Digest) -> bool:
    """Verify both positive admission and changed settings.

    Returns
    -------
    bool
        The changed settings decision.
    """
    inputs = witness()
    assert freeze(inputs).matches(digest), "Refused unchanged plan"
    return freeze(dc.replace(inputs, settings=Digest.of(b"changed"))).matches(digest)


@given(st.sets(st.sampled_from(("episodic", "database", "worker"))))
def test_exact_coverage(names: set[str]) -> None:
    """Exhaust missing, extra and complete matches."""
    expected = workload() | {"database"}
    complete = len(names) == 2 and "worker" not in names
    matched = ready(expected, dict.fromkeys(names, _GOOD))
    assert matched == complete, "Wrong selector coverage"
    assert not ready(frozenset(), {}), "Empty plan passed"


@pytest.mark.parametrize(
    "bad",
    [
        dc.replace(_GOOD, endpoints=0),
        dc.replace(_GOOD, satisfied=False),
        dc.replace(_GOOD, observed=1),
        dc.replace(_GOOD, observed=None),
    ],
)
def test_unready(bad: Observation) -> None:
    """One unhealthy member invalidates an otherwise healthy set."""
    observations = {"api": _GOOD, "db": bad}
    assert not ready(frozenset(observations), observations), "Unhealthy member passed"


@given(length=st.integers(min_value=1, max_value=30), missing=st.booleans())
def test_dependency_chain(*, length: int, missing: bool) -> None:
    """A missing migration blocks even descendants reporting success."""
    items = tuple(
        dc.replace(
            _EP[0], identifier=f"step-{i}", dependencies=(f"step-{i - 1}",) if i else ()
        )
        for i in range(length)
    )
    receipts = dict.fromkeys((item.identifier for item in items), Outcome.PASSED)
    if missing:
        del receipts["step-0"]
    results = assess(items, receipts)
    assert len(results) == length, "Lost a chain member"
    outcome = Outcome.BLOCKED if missing else Outcome.PASSED
    assert set(results.values()) == {outcome}, "Incorrect dependency propagation"
    status = Exit.VALIDATION_FAILED if missing else Exit.SUCCESS
    assert validation_exit(items, receipts) == status, "Wrong chain classification"


@pytest.mark.parametrize(
    "outcome", [Outcome.NOT_REQUESTED, Outcome.SKIPPED, Outcome.FAILED]
)
def test_required_failure(outcome: Outcome) -> None:
    """An explicit skip must never satisfy a required declaration."""
    checks = required_check()
    receipts = dict.fromkeys((item.identifier for item in checks), outcome)
    status = validation_exit(checks, receipts)
    assert status == Exit.VALIDATION_FAILED, "Required check failure ignored"


@pytest.mark.parametrize("outcome", list(Outcome))
def test_optional_dependency(outcome: Outcome) -> None:
    """Optional omissions matter only when a required check depends on them."""
    smoke = _EP[1]
    optional = dc.replace(_EP[0], required=False)
    receipts = {optional.identifier: outcome, smoke.identifier: Outcome.PASSED}
    independent = dc.replace(smoke, dependencies=())
    standalone = validation_exit((optional, independent), receipts)
    assert standalone is Exit.SUCCESS, "Unrelated optional outcome blocked smoke"
    ordered = (optional, smoke)
    results = assess(ordered, receipts)
    assert results[optional.identifier] is outcome, "Lost optional outcome"
    passed = outcome is Outcome.PASSED
    expected = Outcome.PASSED if passed else Outcome.BLOCKED
    assert results[smoke.identifier] is expected, "Bypassed migration dependency"
    status = Exit.SUCCESS if passed else Exit.VALIDATION_FAILED
    assert validation_exit(ordered, receipts) is status, "Required smoke misclassified"
