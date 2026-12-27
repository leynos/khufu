"""Immutable workspace identity and local application selections.

Toolchain and Workspace hold the immutable identities and ordered mappings
constructed by khufu.schemas.workspace. The application service calls
require_match to reject a missing or different selection before checkout access.
"""

import dataclasses as dc
import re

_PART = r"(?:0|[1-9][0-9]*)"
_VERSION = re.compile(rf"{_PART}\.{_PART}\.{_PART}(?:rc{_PART})?")
_DIGEST = re.compile(r"[a-fA-F0-9]{64}")


class _WorkspaceLocationError(ValueError):
    """Keep location metadata separate from exception messages."""

    _message: str

    def __post_init__(self) -> None:
        """Replace positional exception arguments with a fixed diagnostic."""
        super().__init__(self._message)


@dc.dataclass(eq=False, repr=False)
class InvalidPinError(_WorkspaceLocationError):
    """Report the field that prevented construction of an exact identity."""

    field: str
    _message = "Invalid toolchain pin"


class MissingIdentityError(ValueError):
    """No independent toolchain selection was supplied."""


@dc.dataclass(eq=False, repr=False)
class PinMismatchError(_WorkspaceLocationError):
    """The selected toolchain differs from the declared identity."""

    field: str
    _message = "Toolchain differs from workspace pin"


@dc.dataclass(eq=False, repr=False)
class ApplicationMismatchError(_WorkspaceLocationError):
    """A checkout declared a different application identifier."""

    application: str
    _message = "Application differs from workspace mapping"


@dc.dataclass(eq=False, repr=False)
class UnavailableWorkspaceError(_WorkspaceLocationError):
    """The workspace or a mapped checkout could not be opened."""

    application: str | None = None
    _message = "Workspace input unavailable"


@dc.dataclass(frozen=True, slots=True)
class Toolchain:
    """An exact release or explicitly selected local build identity."""

    distribution: str
    version: str
    wheel_sha256: str
    release_lock_sha256: str

    def __post_init__(self) -> None:
        """Check both externally supplied and workspace identities.

        Raises
        ------
        InvalidPinError
            For a different distribution, floating version or invalid digest.
        """
        if self.distribution != "khufu-cli":
            raise InvalidPinError("distribution")
        for field, pattern in (
            ("version", _VERSION),
            ("wheel_sha256", _DIGEST),
            ("release_lock_sha256", _DIGEST),
        ):
            value = getattr(self, field)
            if not isinstance(value, str) or not pattern.fullmatch(value):
                raise InvalidPinError(field)
            object.__setattr__(self, field, value.lower())


def require_match(required: Toolchain, selected: Toolchain | None) -> None:
    """Require exact agreement before resolving any consumer.

    Raises
    ------
    MissingIdentityError
        No independent selection was supplied.
    PinMismatchError
        A field differs, for example the wheel digest.
    """
    if not isinstance(selected, Toolchain):
        raise MissingIdentityError
    for field in dc.fields(Toolchain):
        if getattr(required, field.name) != getattr(selected, field.name):
            raise PinMismatchError(field.name)


@dc.dataclass(frozen=True, slots=True)
class Workspace:
    """A pinned selection with opaque paths sorted by application ID."""

    toolchain: Toolchain
    applications: tuple[tuple[str, str], ...]
    schema_version: int = 1
