"""Verify the independently selected toolchain before opening consumer paths."""

import dataclasses as dc
import typing as typ

from khufu.application.contract import discover
from khufu.domain.workspace import Toolchain
from khufu.schemas.envelope import Exit
from khufu.schemas.workspace import WorkspaceError, decode

if typ.TYPE_CHECKING:
    from khufu.domain.contract import Contract
    from khufu.ports.workspace import WorkspaceSource


def _compare(required: Toolchain, selected: Toolchain | None) -> None:
    """Fail closed on missing evidence or a single differing component.

    Raises
    ------
    WorkspaceError
        For missing or mismatched selection.
    """
    if not isinstance(selected, Toolchain):
        raise WorkspaceError("/toolchain", code="MISSING_TOOLCHAIN_IDENTITY")
    for field in dc.fields(Toolchain):
        if getattr(required, field.name) != getattr(selected, field.name):
            raise WorkspaceError(
                f"/toolchain/{field.name}",
                code="TOOLCHAIN_PIN_MISMATCH",
                exit_code=Exit.CONFLICT,
            )


def _consumer(source: WorkspaceSource, name: str, path: str) -> Contract:
    """Check that the mapping agrees with the consumer's declaration.

    Returns
    -------
    Contract
        The verified application description.

    Raises
    ------
    WorkspaceError
        For an inaccessible root or mismatched identifier.
    """
    pointer = f"/applications/{name}"
    try:
        checkout = source.checkout(path)
    except OSError:
        raise WorkspaceError(pointer) from None
    result = discover(checkout)
    if result.application != name:
        raise WorkspaceError(
            pointer, code="APPLICATION_ID_MISMATCH", exit_code=Exit.CONFLICT
        )
    return result


def inspect_workspace(
    source: WorkspaceSource, selected: Toolchain | None
) -> tuple[Contract, ...]:
    """Discover mapped applications only after exact identity comparison.

    Returns
    -------
    tuple[Contract,...]
        Discovered contracts in application ID order.

    Raises
    ------
    WorkspaceError
        On unreadable workspace input.

    Examples
    --------
    For a matching pin, mappings b and a return contracts a then b.
    """
    try:
        data = source.read()
    except OSError:
        raise WorkspaceError("") from None
    workspace = decode(data)
    _compare(workspace.toolchain, selected)
    return tuple(_consumer(source, name, path) for name, path in workspace.applications)
