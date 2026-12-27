"""Verify the independently selected toolchain before opening consumer paths.

Use khufu.ports.workspace.WorkspaceSource to read the declaration.
After khufu.schemas.workspace.decode, inspect_workspace verifies the selected
toolchain before opening checkouts for khufu.application.contract.discover.
"""

import typing as typ

from khufu.application.contract import discover
from khufu.domain import workspace as model
from khufu.schemas.workspace import decode

if typ.TYPE_CHECKING:
    from khufu.domain.contract import Contract
    from khufu.ports.workspace import WorkspaceSource


def _consumer(source: WorkspaceSource, name: str, path: str) -> Contract:
    """Check that the mapping agrees with the consumer's declaration.

    Returns
    -------
    Contract
        The verified application description.

    Raises
    ------
    UnavailableWorkspaceError
        The checkout could not be opened.
    ApplicationMismatchError
        The declaration names a different application.
    """
    try:
        checkout = source.checkout(path)
    except OSError:
        raise model.UnavailableWorkspaceError(name) from None
    result = discover(checkout)
    if result.application != name:
        raise model.ApplicationMismatchError(name)
    return result


def inspect_workspace(
    source: WorkspaceSource,
    selected: model.Toolchain | None,
    *,
    identifier: str | None = None,
) -> tuple[Contract, ...]:
    """Discover mapped applications only after exact identity comparison.

    MissingIdentityError and PinMismatchError propagate from the pin check.
    ApplicationMismatchError propagates for a different declared identifier.

    Returns
    -------
    tuple[Contract,...]
        Discovered contracts in application ID order.

    Raises
    ------
    UnavailableWorkspaceError
        On unreadable workspace input.

    Examples
    --------
    For a matching pin, mappings b and a return contracts a then b.
    """
    try:
        data = source.read()
    except OSError:
        raise model.UnavailableWorkspaceError from None
    workspace = decode(data)
    model.require_match(workspace.toolchain, selected)
    return tuple(
        _consumer(source, name, path)
        for name, path in workspace.applications
        if identifier is None or identifier == name
    )
