"""Decode check declarations and resolve their dependency order.

The contract decoder calls this schema boundary to produce immutable check
values for application planning. It validates closed fields, Secret
references, pinned images, and dependency edges without executing checks.
"""

import graphlib
import heapq
import typing as typ

from khufu.domain.checks import CATEGORIES, IDENTIFIER, identifier
from khufu.domain.contract import Check, Checks
from khufu.schemas.check_limits import bounded_ids, pinned_image
from khufu.schemas.contract_fields import ContractError, Table

if typ.TYPE_CHECKING:
    from khufu.domain.contract import Variable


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
        table.choice("category", CATEGORIES),
        bounded_ids(table, "dependencies", identifier),
        executor,
        deadline,
        required,
        table.choice("result_schema", ("exit-v1", "json-v1")),
        bounded_ids(table, "artefacts", identifier),
        table.text("entrypoint", IDENTIFIER) if host else None,
        pinned_image(table) if "image" in table.data else None,
        bounded_ids(table, "secret_refs", lambda ref: ref in secrets),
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
        return _prioritize(graph, items)
    except graphlib.CycleError as exc:
        source, target = exc.args[1][:2]
        index = items[target].dependencies.index(source)
        raise ContractError(f"{table.at(target)}/dependencies/{index}") from None


def _prioritize(
    graph: graphlib.TopologicalSorter[str], items: dict[str, Check]
) -> tuple[Check, ...]:
    """Reconsider original category priority after each completed node.

    Returns
    -------
    tuple[Check,...]
        For example, a, b, c stays in order when b requires a.
    """
    graph.prepare()
    positions = {key: index for index, key in enumerate(items)}
    ordered = []
    ready: list[tuple[int, str]] = []
    while graph.is_active():
        for key in graph.get_ready():
            heapq.heappush(ready, (positions[key], key))
        _, key = heapq.heappop(ready)
        ordered.append(items[key])
        graph.done(key)
    return tuple(ordered)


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
    table.closed(*CATEGORIES, "declarations")
    declarations = table.child("declarations", optional=True)
    groups = {key: bounded_ids(table, key, identifier) for key in CATEGORIES}
    items = _resolve(declarations, groups, {v.name for v in variables})
    # Dynamic IDs are user data, not a closed vocabulary of alternatives.
    if declarations.data.keys() != items.keys():
        raise ContractError(declarations.pointer)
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
