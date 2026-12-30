"""Decode the two bounded Podman inspection formats without executing commands."""

import json
import re

from khufu.domain.bootstrap import InspectedImage

_ID = r"[0-9a-f]{64}"
_NODE = re.compile(rf"({_ID}) ({_ID}) (sha256:{_ID})\n")
# Podman limits the ASCII name before the digest. Registry labels may be
# mixed case, but path components and the frozen pin are case sensitive.
_LABEL = r"[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?"
_REGISTRY = rf"{_LABEL}(?:\.{_LABEL})*(?::[0-9]+)?"
_COMPONENT = r"[a-z0-9]+(?:(?:\.|__?|-+)[a-z0-9]+)*"
_REPOSITORY = re.compile(
    rf"(?=.{{1,255}}@)(?:{_REGISTRY}/)?{_COMPONENT}(?:/{_COMPONENT})*@sha256:{_ID}"
)


def container(line: str) -> tuple[str, str, str]:
    """Decode a single full node identity.

    Returns
    -------
    tuple[str, str, str]
        Container, config and reported digest, in wire order.

    Raises
    ------
    ValueError
        For example, a short ID is not a full identity.
    """
    match = _NODE.fullmatch(line)
    if not match:
        msg = "Invalid node projection"
        raise ValueError(msg)
    return match[1], match[2], match[3]


def image(line: str) -> InspectedImage:
    """Decode exactly one config projection without selecting a pin.

    Returns
    -------
    InspectedImage
        All aliases, including any valid unrelated repository.

    Raises
    ------
    ValueError
        For malformed or ambiguous projections.
    """
    if not re.fullmatch(r"[ -~]+\n", line):
        msg = "Invalid image projection"
        raise ValueError(msg)
    config, digest, platform, raw = line[:-1].split(" ", 3)
    return InspectedImage(config, digest, platform, _repositories(raw))


def _repositories(raw: str) -> tuple[str, ...]:
    """Decode distinct aliases without normalizing their spelling.

    Returns
    -------
    tuple[str, ...]
        The original order, for example when the second alias matches.

    Raises
    ------
    ValueError
        On empty, duplicate or invalid entries.
    """
    pins = json.loads(raw)
    if not isinstance(pins, list) or not pins:
        msg = "Invalid repository list"
        raise ValueError(msg)
    if not all(map(_alias, pins)):
        msg = "Invalid repository alias"
        raise ValueError(msg)
    if len(set(pins)) != len(pins):
        msg = "Duplicate repository alias"
        raise ValueError(msg)
    return tuple(pins)


def _alias(value: object) -> bool:
    """Match one fully qualified digest without choosing a repository.

    Returns
    -------
    bool
        False for a malformed alias even if another alias matches.
    """
    return isinstance(value, str) and _REPOSITORY.fullmatch(value) is not None
