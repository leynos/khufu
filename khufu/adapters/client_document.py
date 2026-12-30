"""Restrict a kind-generated kubeconfig to one local embedded identity.

Read only YAML nodes. Never construct user-defined objects, resolve references,
or execute providers. Structural safety does not authenticate the endpoint.
"""

import base64
import dataclasses as dc
import re
import typing as typ

import yaml
from yaml import events, nodes

from khufu.adapters import trust_anchor

_LAST_PORT = 65535
MAX_BYTES = 64 * 1024
_MAX_DEPTH = 10
_MAX_EVENTS = 128


def _reject() -> typ.Never:
    """Fail closed without echoing any client material.

    Raises
    ------
    ValueError
        For unsupported documents.
    """
    msg = "Unsafe Kubernetes configuration"
    raise ValueError(msg)


def _screen(text: str) -> None:
    """Bound nesting before composition and reject explicit YAML features."""
    depth = 0
    for index, event in enumerate(yaml.parse(text, Loader=yaml.BaseLoader)):
        if any((
            index >= _MAX_EVENTS,
            isinstance(event, events.AliasEvent),
            getattr(event, "anchor", None),
            getattr(event, "tag", None),
        )):
            _reject()
        match event:
            case events.CollectionStartEvent():
                depth += 1
            case events.CollectionEndEvent():
                depth -= 1
        if depth > _MAX_DEPTH:
            _reject()


def _text(node: nodes.Node) -> str:
    """Read one string, for example a kind context name.

    Returns
    -------
    str
        The scalar text.
    """
    if not isinstance(node, nodes.ScalarNode):
        _reject()
    return node.value


def _mapping(node: nodes.Node, *fields: str) -> dict[str, nodes.Node]:
    """Accept an exact field set, rejecting even identical duplicate keys.

    Returns
    -------
    dict[str, nodes.Node]
        A closed mapping.
    """
    if not isinstance(node, nodes.MappingNode):
        _reject()
    result = {_text(k): v for k, v in node.value}
    if len(result) != len(node.value) or result.keys() != set(fields):
        _reject()
    return result


def _entry(node: nodes.Node, key: str, name: str) -> nodes.Node:
    """Require one named entry, for example the selected cluster.

    Returns
    -------
    nodes.Node
        The named definition.
    """
    if not isinstance(node, nodes.SequenceNode) or len(node.value) != 1:
        _reject()
    item = _mapping(node.value[0], "name", key)
    if _text(item["name"]) != name:
        _reject()
    return item[key]


def _check(root: nodes.Node, name: str) -> tuple[str, str]:
    """Accept only the local kind shape with inline client material.

    Returns
    -------
    tuple[str, str]
        The server and encoded public certificate from the selected cluster.
    """
    config = _mapping(
        root,
        "apiVersion",
        "kind",
        "preferences",
        "current-context",
        "contexts",
        "clusters",
        "users",
    )
    _mapping(config["preferences"])
    context = _mapping(_entry(config["contexts"], "context", name), "cluster", "user")
    cluster = _mapping(
        _entry(config["clusters"], "cluster", name),
        "server",
        "certificate-authority-data",
    )
    user = _mapping(
        _entry(config["users"], "user", name),
        "client-certificate-data",
        "client-key-data",
    )
    if not all((
        _text(config["apiVersion"]) == "v1",
        _text(config["kind"]) == "Config",
        _text(config["current-context"]) == name,
        _text(context["cluster"]) == name,
        _text(context["user"]) == name,
    )):
        _reject()
    server = _text(cluster["server"])
    require_endpoint(server)
    _embedded(cluster["certificate-authority-data"], *user.values())
    return server, _text(cluster["certificate-authority-data"])


def require_endpoint(server: str) -> None:
    """Permit only the fixed loopback API host and a valid TCP port.

    For example, a leading zero invalidates an otherwise safe port.
    """
    endpoint = re.fullmatch(r"https://127\.0\.0\.1:([1-9][0-9]{0,4})", server)
    if endpoint is None or int(endpoint[1]) > _LAST_PORT:
        _reject()


def _embedded(*items: nodes.Node) -> None:
    """Require non-empty embedded CA, certificate and key data."""
    for data in items:
        if not base64.b64decode(_text(data), validate=True):
            _reject()


def _validated(payload: bytes, context: str) -> tuple[str, str]:
    """Check one private document before selection, for example kind-preview.

    Returns
    -------
    tuple[str,str]
        The validated server and encoded public certificate.

    Raises
    ------
    ValueError
        For malformed or unsafe client input.
    """
    if len(payload) > MAX_BYTES:
        _reject()
    try:
        text = payload.decode()
        _screen(text)
        root = yaml.compose(text, Loader=yaml.BaseLoader)
        if root is None:
            _reject()
        return _check(root, context)
    except yaml.YAMLError, ValueError:
        # Parser marks and decoding errors can carry the private input.
        pass
    msg = "Invalid private client document"
    raise ValueError(msg)


@dc.dataclass(frozen=True, slots=True)
class Selection:
    """Public fields from one bounded private document."""

    endpoint: str
    fingerprint: str


def validate(payload: bytes, context: str) -> str:
    """Check the local kind shape without requiring a usable trust anchor.

    Returns
    -------
    str
        For example, the loopback server for kind-preview.
    """
    return _validated(payload, context)[0]


def select_anchor(payload: bytes, context: str) -> Selection:
    """Require a single canonical CA on the selected cluster.

    Returns
    -------
    Selection
        The endpoint and digest, excluding all private credentials.

    Raises
    ------
    ValueError
        For example, an alternative base64 spelling is invalid.
    """
    server, encoded = _validated(payload, context)
    certificate = base64.b64decode(encoded, validate=True)
    if base64.b64encode(certificate).decode("ascii") != encoded:
        msg = "Invalid embedded certificate"
        raise ValueError(msg)
    return Selection(server, trust_anchor.fingerprint(certificate))
