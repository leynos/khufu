"""Validate check collection bounds before constructing domain declarations.

The check decoder uses these limits to reject oversized IDs, collections, and
executor values with stable field locations before application planning.
"""

import re
import typing as typ

from khufu.schemas.contract_fields import ContractError, Table

if typ.TYPE_CHECKING:
    import collections.abc as cabc

_CAP = 128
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


def bounded_ids(
    table: Table, key: str, validate: cabc.Callable[[str], bool]
) -> tuple[str, ...]:
    """Bound each check array before resolving its members.

    Returns
    -------
    tuple[str,...]
        For example, an ordered tuple of prerequisite IDs.

    Raises
    ------
    ContractError
        On an oversized array.
    """
    raw = table.data.get(key)
    if isinstance(raw, list) and len(raw) > _CAP:
        raise ContractError(table.at(key))
    return table.strings(key, lambda value: len(value) <= _CAP and validate(value))


def pinned_image(table: Table) -> str:
    """Validate ASCII component limits without falling back to a path on bad DNS.

    Returns
    -------
    str
        The original digest-pinned image, including an optional tag.

    Raises
    ------
    ContractError
        On invalid registry, port, path, tag or digest.
    """
    image = table.text("image")
    if not valid_pinned_image(image):
        raise ContractError(table.at("image"))
    return image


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
