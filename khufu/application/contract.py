"""Discover one application's declarative requirements without execution.

Return a domain Contract using khufu.ports.contract.ContractSource for
reads and input checks. Delegate validation to khufu.schemas.contract.decode
and use khufu.schemas.contract_fields.ContractError for checkout failures.
The caller supplies the source so discovery never imports a filesystem adapter.
"""

import typing as typ

from khufu.schemas.contract import decode
from khufu.schemas.contract_fields import ContractError

if typ.TYPE_CHECKING:
    import collections.abc as cabc

    from khufu.domain.contract import Contract
    from khufu.ports.contract import ContractSource


def _inputs(model: Contract) -> cabc.Iterator[tuple[str, str, bool]]:
    """Enumerate checkout paths independently of container mounts.

    Yields
    ------
    tuple[str, str, bool]
        The JSON Pointer, relative path and directory requirement.
    """
    yield "/image/context", model.image.context, True
    yield "/image/dockerfile", model.image.dockerfile, False
    yield "/chart/path", model.chart.path, True
    for index, path in enumerate(model.chart.values):
        yield f"/chart/values/{index}", path, False


def discover(source: ContractSource) -> Contract:
    """Read and validate the application and its checkout inputs.

    Returns
    -------
    Contract
        The same immutable data as the pure decoder.

    Raises
    ------
    ContractError
        On an invalid contract or inaccessible input.

    Examples
    --------
    discover(Checkout(root)).application returns the declared application ID.
    """
    pointer = ""
    try:
        data = source.read()
    except OSError:
        raise ContractError(pointer) from None
    model = decode(data)
    for pointer, path, directory in _inputs(model):
        try:
            source.require(path, directory=directory)
        except OSError:
            raise ContractError(pointer) from None
    return model
