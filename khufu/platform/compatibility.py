"""Check the observed stable-node subset of Helm constraints without I/O."""

import dataclasses as dc
import json
import re
import typing as typ
from hashlib import sha256

if typ.TYPE_CHECKING:
    from khufu.platform.lock import PlatformLock

_COMPONENT = r"(?:0|[1-9][0-9]{0,8})"
_RELEASE = rf"{_COMPONENT}\.{_COMPONENT}\.{_COMPONENT}"
_BOUND = re.compile(rf"(>=|<)({_RELEASE})(?:-0)?")


@dc.dataclass(frozen=True, slots=True)
class Chart:
    """Hold release-side metadata observed from one immutable chart source."""

    name: str
    revision: str
    version: str
    constraint: str
    source: bytes = dc.field(repr=False)


@dc.dataclass(frozen=True, slots=True)
class Helm:
    """Pair the observed Helm version with the executable bytes."""

    version: str
    executable: bytes = dc.field(repr=False)


def _allows(version: tuple[int, ...], term: str) -> bool:
    """Evaluate an inclusive lower or exclusive upper bound.

    For stable nodes, 1.26.0 is above 1.26.0-0 and equal to 1.26.0.
    Both lower tests pass and both upper tests fail.

    Returns
    -------
    bool
        Whether this individual comparison accepts the node.

    Raises
    ------
    ValueError
        If another operator or suffix requires wider Helm semantics.
    """
    parsed = _BOUND.fullmatch(term)
    if parsed is None:
        msg = "UNSUPPORTED_CHART_CONSTRAINT"
        raise ValueError(msg)
    operator, release = parsed.groups()
    bound = tuple(map(int, release.split(".")))
    return version >= bound if operator == ">=" else version < bound


def accepts(node: str, constraint: str) -> bool:
    """Decide the supported conjunction for one stable Kubernetes node.

    For example, 1.31.0 satisfies >=1.26.0-0 <1.32.0-0.

    Returns
    -------
    bool
        True for an absent constraint or a matching conjunction.

    Raises
    ------
    ValueError
        For unsupported node or comparison syntax.
    """
    if not re.fullmatch(_RELEASE, node):
        msg = "INVALID_NODE_VERSION"
        raise ValueError(msg)
    version = tuple(map(int, node.split(".")))
    # Validate later terms even if an earlier comparison already failed.
    terms = constraint.split(" ") if constraint else ()
    decisions = [_allows(version, term) for term in terms]
    return all(decisions)


def _check_chart(chart: Chart, row: dict[str, str]) -> None:
    """Require the observed bytes and metadata to match a single pin.

    Raises
    ------
    ValueError
        On any substitution, for example a changed constraint.
    """
    matches = (
        chart.revision == row["revision"],
        chart.version == row["version"],
        chart.constraint == row["kube_version"],
        sha256(chart.source).hexdigest() == row["sha256"],
    )
    if not all(matches):
        msg = "CHART_PIN_MISMATCH"
        raise ValueError(msg)


def _check_helm(helm: Helm, tool: dict[str, str]) -> None:
    """Require the observed binary identity before evaluating its grammar.

    Raises
    ------
    ValueError
        When a version or byte digest differs from its pin.
    """
    digest = sha256(helm.executable).hexdigest()
    if (helm.version, digest) != (tool["version"], tool["sha256"]):
        msg = "HELM_PIN_MISMATCH"
        raise ValueError(msg)


def preflight(lock: PlatformLock, charts: tuple[Chart, ...], helm: Helm) -> None:
    """Reject an incomplete or incompatible candidate before command dispatch.

    For example, omitting a chart with no constraint still invalidates the set.

    Raises
    ------
    ValueError
        When a chart or executable differs or the node is not supported.
    """
    fields = json.loads(lock.encoding)
    _check_helm(helm, fields["tools"]["helm"])
    expected = fields["charts"]
    if sorted(chart.name for chart in charts) != sorted(expected):
        msg = "CHART_INVENTORY"
        raise ValueError(msg)
    node = fields["images"]["node"]["version"]
    conflicts = []
    for chart in charts:
        _check_chart(chart, expected[chart.name])
        if not accepts(node, chart.constraint):
            conflicts.append(f"{chart.name} {chart.constraint}")
    if conflicts:
        msg = "EMPTY_PLATFORM_INTERSECTION " + ", ".join(sorted(conflicts))
        raise ValueError(msg)
