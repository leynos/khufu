"""Check application inputs using only domain requirements and source operations.

The discovery facade supplies the fixed decoder. Keep schema diagnostics
outside the sequence of source operations.
"""

import typing as typ

from khufu.domain.contract import UnavailableInputError
from khufu.ports.contract import SourceError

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


def check_inputs(
    source: ContractSource, decoder: cabc.Callable[[bytes], Contract]
) -> Contract:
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
    model = decoder(data)
    for field, path, directory in _inputs(model):
        try:
            source.require(path, directory=directory)
        except SourceError:
            raise UnavailableInputError(field) from None
    return model
