"""Bind the one contract decoder and translate refusals for public discovery."""

import typing as typ

from khufu.application._discovery import check_inputs
from khufu.domain.contract import InvalidDeclarationError, UnavailableInputError
from khufu.schemas.contract import decode_requirements
from khufu.schemas.contract_fields import reject_input

if typ.TYPE_CHECKING:
    from khufu.domain.contract import Contract
    from khufu.ports.contract import ContractSource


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
        return check_inputs(source, decode_requirements)
    except (InvalidDeclarationError, UnavailableInputError) as error:
        reject_input(error)
