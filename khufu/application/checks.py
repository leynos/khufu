"""Plan inert checks against exact review evidence for host declarations.

The contract schema supplies typed check declarations, and the CLI consumes
the resulting ordered plan. This module binds approval to immutable
application inputs without invoking a check or command.
"""

import dataclasses as dc
import re

from khufu.domain.contract import Check, Checks, Contract, Variable
from khufu.schemas.check_limits import valid_pinned_image
from khufu.schemas.envelope import Exit, Failure

_IDENTIFIER = re.compile(r"[a-z0-9][a-z0-9_-]{0,127}")
_SECRET_NAME = re.compile(r"[A-Z][A-Z0-9_]{0,127}")
_ENTRYPOINT = _IDENTIFIER
_CATEGORIES = ("migrations", "fixtures", "functional")


@dc.dataclass(frozen=True, slots=True)
class HostApproval:
    """Trusted caller assertion for one declaration in one revision.

    The application boundary matches this assertion to the complete typed
    declaration. The caller must obtain it from the review of the downstream
    plan and preserve the match when binding that plan to a revision.
    """

    application: str
    revision: str
    declaration: Check


@dc.dataclass(frozen=True, slots=True)
class PlannedChecks:
    """Inert ordered requests and only the approvals they consumed."""

    application: str
    revision: str
    ordered: tuple[Check, ...]
    approvals: tuple[HostApproval, ...]


def plan_checks(
    contract: Contract, revision: str, approvals: tuple[HostApproval, ...] = ()
) -> PlannedChecks | Failure:
    """Return inert declarations after checking typed caller authorization.

    A ``HostApproval`` is trusted input from the application caller, not proof
    of reviewer identity. The caller is responsible for issuing it only from
    review of the downstream plan and binding that plan to this revision.
    This function validates direct domain construction, matches complete host
    declarations, and never invokes an entrypoint or command.

    Returns
    -------
    PlannedChecks | Failure
        For example, plan_checks(episodic, commit) refuses its host migration.
    """
    if not re.fullmatch(r"[a-f0-9]{40}(?:[a-f0-9]{24})?", revision):
        return Failure(
            Exit.INVALID_INPUT, "INVALID_REVISION", "Expected a full commit ID"
        )
    if not isinstance(contract, Contract) or not _valid_checks(contract):
        return Failure(
            Exit.INVALID_INPUT,
            "INVALID_CHECKS",
            "Check declarations are malformed or unordered",
            field="/checks",
        )
    if not isinstance(approvals, tuple) or any(
        not isinstance(item, HostApproval) for item in approvals
    ):
        return Failure(
            Exit.INVALID_INPUT,
            "INVALID_APPROVAL",
            "Expected typed host approvals",
            field="/checks",
        )
    consumed = []
    for item in contract.checks.ordered:
        if item.executor == "host":
            approval = HostApproval(contract.application, revision, item)
            if approval not in approvals:
                return Failure(
                    Exit.POLICY_REFUSAL,
                    "HOST_TRUST_REQUIRED",
                    "Review the host check before planning",
                    field=f"/checks/declarations/{item.identifier}/entrypoint",
                )
            consumed.append(approval)
    return PlannedChecks(
        contract.application, revision, contract.checks.ordered, tuple(consumed)
    )


def _valid_checks(contract: Contract) -> bool:
    """Check direct domain values before authorization can create a plan.

    Returns
    -------
    bool
        Whether references, declarations, and ordering are consistent.
    """
    if not _valid_application_inputs(contract):
        return False
    checks = contract.checks
    if not isinstance(checks, Checks):
        return False
    group_by_id = _grouped_checks(checks)
    if group_by_id is None:
        return False
    secret_names = {item.name for item in contract.environment}
    return _ordered_checks(checks, group_by_id, secret_names)


def _valid_application_inputs(contract: Contract) -> bool:
    """Validate fields needed to identify the application and its Secrets.

    Returns
    -------
    bool
        Whether application and environment names have the schema shape.
    """
    return (
        isinstance(contract.application, str)
        and bool(_IDENTIFIER.fullmatch(contract.application))
        and isinstance(contract.environment, tuple)
        and all(
            isinstance(item, Variable)
            and isinstance(item.name, str)
            and bool(_SECRET_NAME.fullmatch(item.name))
            for item in contract.environment
        )
    )


def _grouped_checks(checks: Checks) -> dict[str, str] | None:
    """Build the declaration category index from valid reference groups.

    Returns
    -------
    dict[str, str] | None
        The category for each check ID, or ``None`` for malformed groups.
    """
    groups = (checks.migrations, checks.fixtures, checks.functional)
    if not isinstance(checks.ordered, tuple) or any(
        not _ids(group) for group in groups
    ):
        return None
    group_by_id: dict[str, str] = {}
    for category, group in zip(_CATEGORIES, groups, strict=True):
        for identifier in group:
            if identifier in group_by_id:
                return None
            group_by_id[identifier] = category
    return group_by_id


def _ordered_checks(
    checks: Checks, group_by_id: dict[str, str], secret_names: set[str]
) -> bool:
    """Require every declaration exactly once and every prerequisite first.

    Returns
    -------
    bool
        Whether the ordered declarations match references and dependencies.
    """
    positions: dict[str, int] = {}
    for index, item in enumerate(checks.ordered):
        if not isinstance(item, Check) or not _valid_declaration(item, secret_names):
            return False
        if (
            item.identifier in positions
            or group_by_id.get(item.identifier) != item.category
        ):
            return False
        if any(dependency not in positions for dependency in item.dependencies):
            return False
        positions[item.identifier] = index
    return positions.keys() == group_by_id.keys()


def _valid_declaration(item: Check, secret_names: set[str]) -> bool:
    """Validate fields required by the typed schema and topological planner.

    Returns
    -------
    bool
        Whether all declaration fields are valid for its executor.
    """
    common = (
        isinstance(item.identifier, str)
        and bool(_IDENTIFIER.fullmatch(item.identifier))
        and item.category in _CATEGORIES
        and _unique_ids(item.dependencies)
        and isinstance(item.executor, str)
        and item.executor in {"job", "host"}
        and type(item.deadline_seconds) is int
        and 1 <= item.deadline_seconds <= 2**63 - 1
        and type(item.required) is bool
        and isinstance(item.result_schema, str)
        and item.result_schema in {"exit-v1", "json-v1"}
        and _unique_ids(item.artefacts)
    )
    return common and (
        _valid_host_declaration(item)
        if item.executor == "host"
        else _valid_job_declaration(item, secret_names)
    )


def _valid_host_declaration(item: Check) -> bool:
    """Require a host declaration to contain only its opaque entrypoint.

    Returns
    -------
    bool
        Whether host-specific fields have the approved typed shape.
    """
    return (
        isinstance(item.entrypoint, str)
        and bool(_ENTRYPOINT.fullmatch(item.entrypoint))
        and item.image is None
        and item.secret_refs == ()
    )


def _valid_job_declaration(item: Check, secret_names: set[str]) -> bool:
    """Require Job declarations to use a pinned image and known Secret refs.

    Returns
    -------
    bool
        Whether job-specific fields have the approved typed shape.
    """
    valid_image = item.image is None or valid_pinned_image(item.image)
    valid_refs = (
        isinstance(item.secret_refs, tuple)
        and all(isinstance(reference, str) for reference in item.secret_refs)
        and len(set(item.secret_refs)) == len(item.secret_refs)
        and set(item.secret_refs) <= secret_names
    )
    return item.entrypoint is None and valid_image and valid_refs


def _ids(values: tuple[str, ...]) -> bool:
    """Accept only bounded identifier tuples from schema-shaped values.

    Returns
    -------
    bool
        Whether every item is a valid opaque ID.
    """
    return isinstance(values, tuple) and all(
        isinstance(value, str) and _IDENTIFIER.fullmatch(value) for value in values
    )


def _unique_ids(values: tuple[str, ...]) -> bool:
    """Check identifier syntax and uniqueness together.

    Returns
    -------
    bool
        Whether values are a unique tuple of IDs.
    """
    return _ids(values) and len(set(values)) == len(values)
