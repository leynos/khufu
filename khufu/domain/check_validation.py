"""Validate directly constructed check contracts before host authorization.

The application calls these domain predicates to protect the same limits as
the decoder even when no TOML crosses the boundary.
"""

import re

from khufu.domain.checks import (
    CAP,
    valid_pinned_image,
)
from khufu.domain.checks import identifier as valid_id
from khufu.domain.contract import (
    ENVIRONMENT_NAME,
    IDENTIFIER,
    Check,
    Checks,
    Contract,
    Variable,
)


def valid_checks(contract: Contract) -> bool:
    """Check direct domain values before authorization can create a plan.

    Returns
    -------
    bool
        Whether references, declarations, and ordering are consistent.
    """
    if not _valid_application_inputs(contract):
        return False
    checks = contract.checks
    if not isinstance(checks, Checks) or not checks.consistent():
        return False
    groups = (checks.migrations, checks.fixtures, checks.functional)
    if any(len(group) > CAP for group in groups):
        return False
    secret_names = {item.name for item in contract.environment}
    return all(_valid_declaration(item, secret_names) for item in checks.ordered)


def _valid_application_inputs(contract: Contract) -> bool:
    """Validate fields needed to identify the application and its Secrets.

    Returns
    -------
    bool
        Whether application and environment names have the schema shape.
    """
    if not isinstance(contract, Contract) or not isinstance(
        contract.environment, tuple
    ):
        return False
    return all((
        _matches(IDENTIFIER, contract.application),
        all(
            isinstance(item, Variable) and _matches(ENVIRONMENT_NAME, item.name)
            for item in contract.environment
        ),
    ))


def _matches(pattern: str, value: object) -> bool:
    """Check a name without assuming annotations were enforced.

    Returns
    -------
    bool
        True for strings matching the full grammar.
    """
    return isinstance(value, str) and re.fullmatch(pattern, value) is not None


def _valid_declaration(item: Check, secret_names: set[str]) -> bool:
    """Validate fields required by the typed schema and topological planner.

    Returns
    -------
    bool
        Whether all declaration fields are valid for its executor.
    """
    if not _valid_limits(item):
        return False
    if item.executor == "host":
        return _valid_host_declaration(item)
    return item.executor == "job" and _valid_job_declaration(item, secret_names)


def valid_review_fields(item: object) -> bool:
    """Check approval field types before comparing a reviewed declaration.

    Returns
    -------
    bool
        False for numeric aliases such as an integer in place of required.
    """
    if not isinstance(item, Check):
        return False
    return all((
        _valid_limits(item),
        isinstance(item.executor, str),
        isinstance(item.category, str),
        isinstance(item.image, str | None),
        isinstance(item.entrypoint, str | None),
        isinstance(item.secret_refs, tuple)
        and all(isinstance(name, str) for name in item.secret_refs),
    ))


def _valid_limits(item: Check) -> bool:
    """Check result limits common to both executors.

    Returns
    -------
    bool
        Whether the deadline, status, schema and list values are valid.
    """
    return all((
        valid_id(item.identifier),
        type(item.deadline_seconds) is int and 1 <= item.deadline_seconds <= 2**63 - 1,
        type(item.required) is bool,
        isinstance(item.result_schema, str)
        and item.result_schema in {"exit-v1", "json-v1"},
        _unique_ids(item.dependencies),
        _unique_ids(item.artefacts),
    ))


def _valid_host_declaration(item: Check) -> bool:
    """Require a host declaration to contain only its opaque entrypoint.

    Returns
    -------
    bool
        Whether host-specific fields have the approved typed shape.
    """
    return all((valid_id(item.entrypoint), item.image is None, item.secret_refs == ()))


def _valid_job_declaration(item: Check, secret_names: set[str]) -> bool:
    """Require Job declarations to use a pinned image and known Secret refs.

    Returns
    -------
    bool
        Whether job-specific fields have the approved typed shape.
    """
    valid_image = item.image is None or valid_pinned_image(item.image)
    return all((
        item.entrypoint is None,
        valid_image,
        _valid_refs(item.secret_refs, secret_names),
    ))


def _valid_refs(refs: tuple[str, ...], names: set[str]) -> bool:
    """Validate bounded references before comparing them to declared names.

    Returns
    -------
    bool
        True for unique references to known variables.
    """
    if not isinstance(refs, tuple) or len(refs) > CAP:
        return False
    if not all(isinstance(ref, str) and len(ref) <= CAP for ref in refs):
        return False
    return len(set(refs)) == len(refs) and names.issuperset(refs)


def _ids(values: tuple[str, ...]) -> bool:
    """Accept only bounded identifier tuples from schema-shaped values.

    Returns
    -------
    bool
        Whether every item is a valid opaque ID.
    """
    return (
        isinstance(values, tuple) and len(values) <= CAP and all(map(valid_id, values))
    )


def _unique_ids(values: tuple[str, ...]) -> bool:
    """Check identifier syntax and uniqueness together.

    Returns
    -------
    bool
        Whether values are a unique tuple of IDs.
    """
    return _ids(values) and len(set(values)) == len(values)
