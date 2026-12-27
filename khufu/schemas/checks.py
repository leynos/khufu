"""Resolve inert application checks in deterministic dependency order."""

import graphlib
import re
import typing as typ

from khufu.domain.contract import Check, Checks
from khufu.schemas.contract_fields import ContractError, Table

if typ.TYPE_CHECKING:
    from khufu.domain.contract import Variable

_CATEGORIES = ("migrations", "fixtures", "functional")
_LABEL = r"[a-z0-9](?:[a-z0-9-]*[a-z0-9])?"
_REGISTRY = rf"{_LABEL}(?:\.{_LABEL})*(?::[0-9]+)?"
_COMPONENT = r"[a-z0-9]+(?:(?:[._]|__|-+)[a-z0-9]+)*"
_IMAGE = (
    # Registry names have a dot or port, or are localhost. Count only the
    # ASCII path bytes before the tag or digest, including namespace slashes.
    rf"(?:(?=localhost/|[^/]*[.:]){_REGISTRY}/)?"
    r"(?=[a-z0-9._/-]{1,255}[:@])"
    rf"{_COMPONENT}(?:/{_COMPONENT})*"
    r"(?::[a-zA-Z0-9_][a-zA-Z0-9_.-]{0,127})?@sha256:[0-9a-f]{64}"
)


def _identifier(value: str) -> bool:
    """Recognize opaque IDs such as alembic-upgrade.

    Returns
    -------
    bool
        Whether the value is a bounded identifier.
    """
    return bool(re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,127}", value))


def _declaration(table: Table, name: str, secrets: set[str]) -> Check:
    """Validate one check without interpreting its entrypoint.

    Returns
    -------
    Check
        For example, a job with no image uses the application image.
    """
    executor = table.choice("executor", ("job", "host"))
    host = executor == "host"
    extra = ("entrypoint",) if host else ("image", "secret_refs")
    table.closed(
        "category",
        "dependencies",
        "executor",
        "deadline_seconds",
        "required",
        "result_schema",
        "artefacts",
        *extra,
    )
    deadline, required = _limits(table)
    return Check(
        name,
        table.choice("category", _CATEGORIES),
        table.strings("dependencies", _identifier),
        executor,
        deadline,
        required,
        table.choice("result_schema", ("exit-v1", "json-v1")),
        table.strings("artefacts", _identifier),
        table.text("entrypoint", r"[a-z0-9][a-z0-9_-]{0,127}") if host else None,
        table.text("image", _IMAGE) if "image" in table.data else None,
        table.strings("secret_refs", lambda ref: ref in secrets),
    )


def _order(table: Table, items: dict[str, Check]) -> tuple[Check, ...]:
    """Resolve each prerequisite before the dependent assertion.

    Returns
    -------
    tuple[Check, ...]
        For example, migration followed by profile creation.

    Raises
    ------
    ContractError
        On a dangling edge or cycle.
    """
    graph = graphlib.TopologicalSorter[str]()
    for name, item in items.items():
        for index, edge in enumerate(item.dependencies):
            if edge not in items:
                raise ContractError(f"{table.at(name)}/dependencies/{index}")
        graph.add(name, *item.dependencies)
    try:
        return tuple(items[key] for key in graph.static_order())
    except graphlib.CycleError as exc:
        source, target = exc.args[1][:2]
        index = items[target].dependencies.index(source)
        raise ContractError(f"{table.at(target)}/dependencies/{index}") from None


def checks(table: Table, variables: tuple[Variable, ...]) -> Checks:
    """Require a one-to-one mapping between references and declarations.

    Returns
    -------
    Checks
        Ordered declarations and original category lists.

    Raises
    ------
    ContractError
        On an unreferenced check declaration.
    """
    table.closed(*_CATEGORIES, "declarations")
    declarations = table.child("declarations", optional=True)
    groups = {key: table.strings(key, _identifier) for key in _CATEGORIES}
    items = _resolve(declarations, groups, {v.name for v in variables})
    # Dynamic IDs are user data, not a closed vocabulary of alternatives.
    if extra := declarations.data.keys() - items.keys():
        key = min(extra)
        pointer = declarations.at(key) if _identifier(key) else declarations.pointer
        raise ContractError(pointer)
    return Checks(
        groups["migrations"],
        groups["fixtures"],
        groups["functional"],
        _order(declarations, items),
    )


def _limits(table: Table) -> tuple[int, bool]:
    """Read the deadline and status.

    Returns
    -------
    tuple[int,bool]
        For example, (90, True).

    Raises
    ------
    ContractError
        On invalid limits or missing lists.
    """
    deadline = table.data.get("deadline_seconds")
    if type(deadline) is not int or not 1 <= deadline <= 2**63 - 1:
        raise ContractError(table.at("deadline_seconds"))
    required = table.data.get("required")
    if not isinstance(required, bool):
        raise ContractError(table.at("required"))
    missing = {"dependencies", "artefacts"} - table.data.keys()
    if missing:
        raise ContractError(table.at(min(missing)))
    return deadline, required


def _resolve(
    declarations: Table, groups: dict[str, tuple[str, ...]], secrets: set[str]
) -> dict[str, Check]:
    """Pair references with declarations.

    Returns
    -------
    dict[str,Check]
        One entry per ID.

    Raises
    ------
    ContractError
        On unresolved or duplicate IDs.
    """
    items = {}
    for category, names in groups.items():
        for index, name in enumerate(names):
            if name not in declarations.data or name in items:
                raise ContractError(f"/checks/{category}/{index}")
            child = declarations.child(name)
            item = _declaration(child, name, secrets)
            if item.category != category:
                raise ContractError(child.at("category"), (category,))
            items[name] = item
    return items
