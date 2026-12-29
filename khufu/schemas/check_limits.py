"""Validate check collection bounds before constructing domain declarations.

The check decoder uses these limits to reject oversized IDs, collections, and
executor values with stable field locations before application planning.
"""

import typing as typ

from khufu.domain.checks import CAP, valid_pinned_image
from khufu.schemas.contract_fields import ContractError, Table

if typ.TYPE_CHECKING:
    import collections.abc as cabc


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
    if isinstance(raw, list) and len(raw) > CAP:
        raise ContractError(table.at(key))
    return table.strings(key, lambda value: len(value) <= CAP and validate(value))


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
