"""Immutable workspace identity and local application selections."""

import dataclasses as dc
import re

_PART = r"(?:0|[1-9][0-9]*)"
_VERSION = re.compile(rf"{_PART}\.{_PART}\.{_PART}(?:rc{_PART})?")
_DIGEST = re.compile(r"[a-fA-F0-9]{64}")


class InvalidPinError(ValueError):
    """Report the field that prevented construction of an exact identity."""

    def __init__(self, field: str) -> None:
        """Retain the field name without including its contents."""
        super().__init__("Invalid toolchain pin")
        self.field = field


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


@dc.dataclass(frozen=True, slots=True)
class Workspace:
    """A pinned selection with opaque paths sorted by application ID."""

    toolchain: Toolchain
    applications: tuple[tuple[str, str], ...]
    schema_version: int = 1
