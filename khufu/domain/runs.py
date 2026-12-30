"""Decide readiness and check outcomes from authenticated worker observations."""

import dataclasses as dc
import enum
import typing as typ

if typ.TYPE_CHECKING:
    import collections.abc as cabc

    from khufu.domain.checks import Check


@dc.dataclass(frozen=True, slots=True, kw_only=True)
class Observation:
    """One selected workload and its ready service endpoint count."""

    endpoints: int
    satisfied: bool
    generation: int | None = None
    observed: int | None = None


def _current(item: Observation) -> bool:
    """Reject stale conditions even if the previous deployment was healthy.

    Returns
    -------
    bool
        For example, generation two with observed generation one fails.
    """
    return (
        item.satisfied is True
        and type(item.endpoints) is int
        and item.endpoints > 0
        and item.generation == item.observed
    )


def ready(
    expected: frozenset[str], observations: cabc.Mapping[str, Observation]
) -> bool:
    """Require coverage of every workload selected by the frozen plan.

    Returns
    -------
    bool
        For example, ready(frozenset({"api"}), {}) is false.
    """
    return (
        bool(expected)
        and expected == observations.keys()
        and all(_current(item) for item in observations.values())
    )


class Outcome(enum.StrEnum):
    """Report vocabulary for a single check."""

    PASSED = "passed"
    FAILED = "failed"
    BLOCKED = "blocked"
    SKIPPED = "skipped"
    NOT_REQUESTED = "not_requested"


def assess(
    ordered: tuple[Check, ...], receipts: cabc.Mapping[str, Outcome]
) -> dict[str, Outcome]:
    """Propagate unavailable prerequisites in the planner's validated order.

    Returns
    -------
    dict[str, Outcome]
        For example, a missing migration blocks its dependent smoke check
        even when a stray success receipt exists for the smoke check.
    """
    results: dict[str, Outcome] = {}
    for item in ordered:
        outcome = receipts.get(item.identifier, Outcome.BLOCKED)
        unmet = any(results.get(key) is not Outcome.PASSED for key in item.dependencies)
        absent = outcome in {Outcome.SKIPPED, Outcome.NOT_REQUESTED}
        missing_required = item.required and absent
        if unmet or missing_required:
            outcome = Outcome.BLOCKED
        results[item.identifier] = outcome
    return results
