"""Project assessed checks and frozen plan identities into public evidence."""

import dataclasses as dc
import json
import re
import typing as typ
from html import escape

from khufu.domain.checks import IDENTIFIER
from khufu.domain.plan_shape import canonical_plan
from khufu.domain.runs import Outcome

if typ.TYPE_CHECKING:
    from khufu.domain.ledger import Digest
    from khufu.domain.plans import FrozenPlan

_VERSION = re.compile(r"[0-9][0-9a-zA-Z.+_-]{0,63}")
_LIMIT = 1 << 20
_TAG = {
    Outcome.FAILED: "failure",
    Outcome.BLOCKED: "error",
    Outcome.SKIPPED: "skipped",
    Outcome.NOT_REQUESTED: "skipped",
}


@dc.dataclass(frozen=True, slots=True, kw_only=True)
class Run:
    """Trusted worker observations after dependency propagation, in Unix time."""

    plan: Digest
    environment: Digest
    release: str
    dependencies: dict[str, str]
    started_ms: int
    finished_ms: int
    outcomes: dict[str, Outcome]
    exclusions: tuple[str, ...]
    mode: str = "supervised"


def _valid_run(run: Run) -> bool:
    """Reject ambiguous time intervals and uncontrolled metadata.

    Returns
    -------
    bool
        False for a negative duration or unrecognized execution mode.
    """
    return all((
        type(run.started_ms) is int,
        type(run.finished_ms) is int,
        0 <= run.started_ms <= run.finished_ms,
        run.mode in {"supervised", "foreground"},
        _VERSION.fullmatch(run.release),
        bool(run.dependencies),
        all(_VERSION.fullmatch(v) for v in run.dependencies.values()),
        all(re.fullmatch(IDENTIFIER, k) for k in (*run.dependencies, *run.exclusions)),
        all(isinstance(item, Outcome) for item in run.outcomes.values()),
    ))


def _matching_source(plan: FrozenPlan, run: Run) -> dict:
    """Bind the assessed outcomes to their authenticated plan.

    Returns
    -------
    dict
        Canonical source fields including the ordered check commitments.

    Raises
    ------
    ValueError
        A receipt references another plan or check selection.
    """
    if not plan.matches(run.plan) or not canonical_plan(plan.encoding):
        message = "Invalid report plan"
        raise ValueError(message)
    source = json.loads(plan.encoding)
    expected = {item["id"] for item in source["checks"]}
    if expected != run.outcomes.keys() or not _valid_run(run):
        message = "Inconsistent report evidence"
        raise ValueError(message)
    return source


def _project(plan: FrozenPlan, run: Run) -> dict[str, object]:
    """Copy only approved fields from a matching plan.

    Returns
    -------
    dict[str, object]
        Public evidence without binding names or authorization references.
    """
    source = _matching_source(plan, run)
    fields = ("application", "revision", "image", "chart", "overlays", "contract")
    return {
        **{name: source[name] for name in fields},
        "schema_version": 1,
        "contract_schema": 1,
        "plan": run.plan.value.hex(),
        "environment": run.environment.value.hex(),
        "platform_lock": source["compatibility"]["lock"],
        "release": run.release,
        "dependencies": run.dependencies,
        "started_ms": run.started_ms,
        "finished_ms": run.finished_ms,
        "duration_ms": run.finished_ms - run.started_ms,
        "mode": run.mode,
        "checks": run.outcomes,
        "coverage": source["suite"],
        "exclusions": sorted(set(run.exclusions)),
    }


@dc.dataclass(frozen=True, slots=True)
class Report:
    """Freeze a single canonical observation for both delivery formats."""

    canonical: bytes

    def __init__(self, plan: FrozenPlan, run: Run) -> None:
        """Freeze only matched and bounded observations.

        Raises
        ------
        ValueError
            The public report exceeds the artefact budget.
        """
        record = _project(plan, run)
        encoded = json.dumps(record, sort_keys=True, separators=(",", ":")).encode()
        if len(encoded) > _LIMIT:
            message = "Oversized report"
            raise ValueError(message)
        object.__setattr__(self, "canonical", encoded)

    def junit(self) -> bytes:
        """Represent blocked checks as errors separately from failed assertions.

        Returns
        -------
        bytes
            One test suite with one case per selected check.
        """
        record = json.loads(self.canonical)
        checks = record["checks"]
        tags = [_TAG.get(Outcome(item)) for item in checks.values()]
        header = (
            f'<testsuite name="{escape(record["application"])}" tests="{len(tags)}" '
            f'errors="{tags.count("error")}" failures="{tags.count("failure")}" '
            f'skipped="{tags.count("skipped")}">'
        )
        cases = []
        for (name, outcome), tag in zip(checks.items(), tags, strict=True):
            status = f'<{tag} type="{escape(outcome)}"/>' if tag else ""
            cases.append(f'<testcase name="{escape(name)}">{status}</testcase>')
        return (header + "".join(cases) + "</testsuite>").encode()
