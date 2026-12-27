"""Discover one application's declarative requirements without execution.

Return a domain Contract using khufu.ports.contract.ContractSource for
reads and input checks. Delegate validation to khufu.schemas.contract.decode
and translate unavailable inputs only at the public discovery boundary.
The caller supplies the source so discovery never imports a filesystem adapter.
"""

import typing as typ

from khufu.domain.contract import UnavailableInputError
from khufu.ports.contract import SourceError
from khufu.schemas.contract import decode
from khufu.schemas.contract_fields import reject_input

if typ.TYPE_CHECKING:
    import collections.abc as cabc

    from khufu.domain.contract import Contract
    from khufu.ports.contract import ContractSource


def _inputs(model: Contract) -> cabc.Iterator[tuple[tuple[str, ...], str, bool]]:
    """Enumerate checkout paths independently of container mounts.

    Yields
    ------
    tuple[tuple[str, ...], str, bool]
        The field location, relative path and directory requirement.
    """
    yield ("image", "context"), model.image.context, True
    yield ("image", "dockerfile"), model.image.dockerfile, False
    yield ("chart", "path"), model.chart.path, True
    for index, path in enumerate(model.chart.values):
        yield ("chart", "values", str(index)), path, False


def discover(source: ContractSource) -> Contract:
    """Read and validate the application and its checkout inputs.

    ContractError reports invalid declarations and unavailable inputs.

    Returns
    -------
    Contract
        The same immutable data as the pure decoder.

    Examples
    --------
    discover(Checkout(root)).application returns the declared application ID.
    """
    try:
        return _discover(source)
    except UnavailableInputError as error:
        reject_input(error)


def _discover(source: ContractSource) -> Contract:
    """Check all declared references using only application field locations.

    Returns
    -------
    Contract
        A validated declaration with accessible inputs.

    Raises
    ------
    UnavailableInputError
        When a source refuses the declaration or one referenced input.
    """
    try:
        data = source.read()
    except SourceError:
        raise UnavailableInputError from None
    model = decode(data)
    for field, path, directory in _inputs(model):
        try:
            source.require(path, directory=directory)
        except SourceError:
            raise UnavailableInputError(field) from None
    return model
