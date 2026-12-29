"""Share check validation between typed callers and contract decoding.

The pure rules here constrain identifiers and executor references irrespective
of which input adapter constructs the declaration. No wire types are needed.
"""

import dataclasses as dc
import enum
import graphlib
import heapq
import re

IDENTIFIER = r"[a-z0-9][a-z0-9_-]{0,127}"
CATEGORIES = ("migrations", "fixtures", "functional")
CAP = 128
_MAX_PORT = 65535
_MAX_IMAGE = 716
_LABEL = r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?"
_REGISTRY = (
    rf"(?=[a-z0-9.-]{{1,253}}(?::|$)){_LABEL}(?:\.{_LABEL})*(?::([0-9]{{1,5}}))?"
)
_COMPONENT = r"[a-z0-9]+(?:(?:[._]|__|-+)[a-z0-9]+)*"
_PIN = (
    r"(?=[a-z0-9._/-]{1,255}[:@])"
    rf"{_COMPONENT}(?:/{_COMPONENT})*"
    r"(?::[a-zA-Z0-9_][a-zA-Z0-9_.-]{0,127})?@sha256:[0-9a-f]{64}"
)


@dc.dataclass(frozen=True, slots=True)
class Check:
    """A closed, inert declaration identified within one application."""

    identifier: str
    category: str
    dependencies: tuple[str, ...]
    executor: str
    deadline_seconds: int
    required: bool
    result_schema: str
    artefacts: tuple[str, ...]
    entrypoint: str | None
    image: str | None
    secret_refs: tuple[str, ...]


def valid_source_revision(value: object) -> bool:
    """Recognize a full lowercase Git object ID for a reviewed source tree.

    Returns
    -------
    bool
        True for 40 or 64 hexadecimal digits, false for abbreviated IDs.
    """
    if not isinstance(value, str) or len(value) not in {40, 64}:
        return False
    return re.fullmatch(r"[a-f0-9]+", value) is not None


def identifier(value: object) -> bool:
    """Recognize opaque IDs such as alembic-upgrade.

    Returns
    -------
    bool
        Whether the value is a bounded identifier.
    """
    return isinstance(value, str) and re.fullmatch(IDENTIFIER, value) is not None


def valid_pinned_image(image: object) -> bool:
    """Check a typed image value without reflecting it in diagnostics.

    Returns
    -------
    bool
        Whether it is a bounded, digest-pinned image reference.
    """
    if not isinstance(image, str) or len(image) > _MAX_IMAGE:
        return False
    reference = image
    if registry := re.match(r"(localhost|[^/]*[.:][^/]*)/", image):
        if not _valid_registry(registry[1]):
            return False
        reference = image[registry.end() :]
    return re.fullmatch(_PIN, reference) is not None


def _valid_registry(value: str) -> bool:
    """Check DNS labels and the optional port together.

    Returns
    -------
    bool
        True for localhost:5000, false for localhost:0.
    """
    match = re.fullmatch(_REGISTRY, value)
    if not match:
        return False
    port = match[1]
    return port is None or 1 <= int(port) <= _MAX_PORT


class Reason(enum.Enum):
    """Distinguish invalid inputs from a missing trusted assertion."""

    REVISION = enum.auto()
    CHECKS = enum.auto()
    APPROVAL = enum.auto()
    HOST_TRUST = enum.auto()


@dc.dataclass(frozen=True, slots=True)
class CheckRefusal:
    """Describe the rejected request without choosing a wire diagnostic."""

    reason: Reason
    identifier: str | None = None


def prioritize(items: dict[str, Check]) -> tuple[Check, ...]:
    """Reconsider category priority after each selection in a closed graph.

    Callers verify all prerequisites exist first. A cycle raises CycleError.

    Returns
    -------
    tuple[Check,...]
        For example, a, b, c stays in order when b requires a.
    """
    graph = graphlib.TopologicalSorter({
        key: item.dependencies for key, item in items.items()
    })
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


def _dependencies_met(edges: tuple[str, ...], seen: dict[str, Check]) -> bool:
    """Require immutable references to checks already visited.

    Returns
    -------
    bool
        True for an empty tuple or valid predecessors.
    """
    return isinstance(edges, tuple) and all(
        identifier(key) and key in seen for key in edges
    )


def ordered_checks(items: tuple[Check, ...], expected: dict[str, str]) -> bool:
    """Verify the one-to-one mapping in a single forward pass.

    Returns
    -------
    bool
        True only if every dependency has already been accepted.
    """
    seen: dict[str, Check] = {}
    for item in items:
        if not isinstance(item, Check) or not identifier(item.identifier):
            return False
        if not all((
            item.identifier not in seen,
            expected.get(item.identifier) == item.category,
            _dependencies_met(item.dependencies, seen),
        )):
            return False
        seen[item.identifier] = item
    if seen.keys() != expected.keys():
        return False
    return items == prioritize({key: seen[key] for key in expected})
