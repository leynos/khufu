"""Decode workspace v1 without touching the application filesystem.

The decoder constructs khufu.domain.workspace values and raises WorkspaceError
for invalid declarations. The inspection_failure mapper translates discovery
refusals into khufu.schemas.envelope diagnostics without exposing paths.
"""

import dataclasses as dc
import re

from khufu.domain.contract import IDENTIFIER
from khufu.domain.workspace import (
    ApplicationMismatchError,
    InvalidPinError,
    MissingIdentityError,
    PinMismatchError,
    Toolchain,
    UnavailableWorkspaceError,
    Workspace,
)
from khufu.schemas.contract import version_one_document
from khufu.schemas.contract_fields import ContractError, Table
from khufu.schemas.envelope import Exit, Failure


class WorkspaceError(ValueError):
    """A safe workspace problem ready for the shared response writer."""

    def __init__(
        self,
        pointer: str,
        *,
        code: str = "INVALID_WORKSPACE",
        exit_code: Exit = Exit.INVALID_INPUT,
        allowed: tuple[str, ...] = (),
    ) -> None:
        """Report a deterministic location without rejected input or host paths."""
        super().__init__("Workspace validation failed")
        self.failure = Failure(
            exit_code, code, str(self), field=pointer, allowed=allowed
        )


def inspection_failure(
    error: MissingIdentityError
    | PinMismatchError
    | ApplicationMismatchError
    | UnavailableWorkspaceError,
) -> Failure:
    """Translate discovery refusals at the machine response boundary.

    Returns
    -------
    Failure
        The workspace diagnostic, for example a conflict on the wheel digest.
    """
    match error:
        case MissingIdentityError():
            return WorkspaceError(
                "/toolchain", code="MISSING_TOOLCHAIN_IDENTITY"
            ).failure
        case PinMismatchError(field=field):
            return WorkspaceError(
                f"/toolchain/{field}",
                code="TOOLCHAIN_PIN_MISMATCH",
                exit_code=Exit.CONFLICT,
            ).failure
        case ApplicationMismatchError(application=name):
            return WorkspaceError(
                f"/applications/{name}",
                code="APPLICATION_ID_MISMATCH",
                exit_code=Exit.CONFLICT,
            ).failure
        case UnavailableWorkspaceError(application=name):
            pointer = f"/applications/{name}" if name else ""
            return WorkspaceError(pointer).failure


def _identity(table: Table) -> Toolchain:
    """Decode only exact, complete pin records.

    Returns
    -------
    Toolchain
        A validated local or release identity.

    Raises
    ------
    WorkspaceError
        On invalid toolchain selection.
    """
    names = tuple(field.name for field in dc.fields(Toolchain))
    table.closed(*names)
    try:
        return Toolchain(*(table.text(key) for key in names))
    except InvalidPinError as error:
        allowed = ("khufu-cli",) if error.field == "distribution" else ()
        raise WorkspaceError(
            table.at(error.field), code="INVALID_TOOLCHAIN_PIN", allowed=allowed
        ) from None


def _applications(table: Table) -> tuple[tuple[str, str], ...]:
    """Collect path strings without resolving or expanding them.

    Returns
    -------
    tuple[tuple[str,str],...]
        Mapping entries in stable identifier order.

    Raises
    ------
    WorkspaceError
        For missing mappings or malformed identifiers.
    """
    if not table.data:
        raise WorkspaceError(table.pointer)
    entries = []
    for name in sorted(table.data):
        if not re.fullmatch(IDENTIFIER, name):
            raise WorkspaceError(table.pointer)
        entries.append((name, table.text(name)))
    return tuple(entries)


def decode(data: bytes) -> Workspace:
    """Parse workspace bytes into a pinned set of application paths.

    Returns
    -------
    Workspace
        The exact identity and sorted application mappings.

    Raises
    ------
    WorkspaceError
        If any field is invalid.

    Examples
    --------
    A valid mapping for demo preserves its path ../demo until pin comparison.
    """
    try:
        root = version_one_document(data)
        root.closed("schema_version", "toolchain", "applications")
        pin = _identity(root.child("toolchain"))
        return Workspace(pin, _applications(root.child("applications")))
    except ContractError as error:
        pointer = error.failure.field or ""
        code = (
            "INVALID_TOOLCHAIN_PIN"
            if pointer.split("/")[1:2] == ["toolchain"]
            else "INVALID_WORKSPACE"
        )
        raise WorkspaceError(
            pointer, code=code, allowed=error.failure.allowed
        ) from None
