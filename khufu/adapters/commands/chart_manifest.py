"""Inspect a bounded client render without exposing Helm output.

This adapter supports the single application Deployment used by the extraction
charts. Reject ambiguous YAML before interpreting any Kubernetes fields.
"""

import dataclasses as dc
import typing as typ

import yaml
from yaml.events import AliasEvent, CollectionEndEvent, CollectionStartEvent

from khufu.adapters.commands.chart_workload import application_container
from khufu.domain.releases import BindingError

_MAX_BYTES = 2 * 1024 * 1024
_MAX_DEPTH = 64
_MAX_EVENTS = 50000


@dc.dataclass(frozen=True, slots=True)
class Projection:
    """Identify a required variable and key, or a whole Secret when key is None."""

    variable: str
    key: str | None


def _unique(node: yaml.Node) -> bool:
    """Check every mapping before conversion can discard duplicate keys.

    Returns
    -------
    bool
        Whether all keys are unique strings, including in nested sequences.
    """
    match node:
        case yaml.SequenceNode():
            return all(_unique(child) for child in node.value)
        case yaml.MappingNode():
            keys = [
                key.value for key, _ in node.value if key.tag == "tag:yaml.org,2002:str"
            ]
            return len(set(keys)) == len(node.value) and all(
                _unique(value) for _, value in node.value
            )
        case _:
            return isinstance(node, yaml.ScalarNode)


def _bounded(text: str) -> bool:
    """Limit input before construction, including alias and nesting controls.

    Returns
    -------
    bool
        Whether a render fits the supported document subset.
    """
    if len(text.encode()) > _MAX_BYTES:
        return False
    depth = 0
    for count, event in enumerate(yaml.parse(text, Loader=yaml.SafeLoader), 1):
        if count > _MAX_EVENTS or isinstance(event, AliasEvent):
            return False
        if getattr(event, "tag", None) is not None:
            return False
        match event:
            case CollectionStartEvent():
                depth += 1
            case CollectionEndEvent():
                depth -= 1
        if depth > _MAX_DEPTH:
            return False
    return all(_unique(root) for root in yaml.compose_all(text, Loader=yaml.SafeLoader))


def _binding(
    container: dict[str, typ.Any], reference: str, expected: Projection
) -> bool:
    """Require one direct field or one unprefixed import with no shadow.

    Returns
    -------
    bool
        Whether the required Secret matches the expected projection.
    """
    values = [
        item for item in container.get("env", []) if item["name"] == expected.variable
    ]
    if not expected.variable:
        return False
    if expected.key is None:
        return not values and container.get("envFrom") == [
            {"secretRef": {"name": reference}}
        ]
    return _direct_binding(container, values, reference, expected)


def _direct_binding(
    container: dict[str, typ.Any],
    values: list[dict[str, typ.Any]],
    reference: str,
    expected: Projection,
) -> bool:
    """Check one required key without whole-Secret imports.

    Returns
    -------
    bool
        Whether exactly one variable uses the named key and literal false
        optional flag. Numeric zero compares equal but is not a YAML boolean.
    """
    imports = [item for item in container.get("envFrom", []) if "secretRef" in item]
    if imports or not expected.key:
        return False
    source = {"name": reference, "key": expected.key, "optional": False}
    return (
        values == [{"name": expected.variable, "valueFrom": {"secretKeyRef": source}}]
        and values[0]["valueFrom"]["secretKeyRef"]["optional"] is False
    )


class SecretTarget(typ.NamedTuple):
    """Bind the required Secret name to its release namespace."""

    namespace: str
    reference: str


def verify_manifest(
    text: str, image: str, target: SecretTarget, expected: Projection
) -> None:
    """Require the imported image and exact application Secret before hashing.

    For example, an ignored repository override fails even when Helm exits zero.

    Raises
    ------
    BindingError
        On unsupported documents, image drift or a changed Secret binding.
    """
    valid = False
    try:
        if _bounded(text):
            container = application_container(
                yaml.safe_load_all(text), target.namespace
            )
            valid = all((
                container["image"] == image,
                container["imagePullPolicy"] == "Never",
                _binding(container, target.reference, expected),
            ))
    except (
        yaml.YAMLError,
        ValueError,
        TypeError,
        KeyError,
        AttributeError,
        OverflowError,
    ):
        valid = False
    if not valid:
        msg = "Rendered workload refused"
        raise BindingError(msg)
