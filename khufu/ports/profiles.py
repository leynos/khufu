"""Storage boundary for the host profile collection."""

import collections.abc as cabc
import typing as typ

from khufu.domain.profiles import Records

type Change = cabc.Callable[[Records], None]


class UnsafeStorageError(ValueError):
    """Storage does not meet the privacy or integrity requirements."""


class IndeterminateWriteError(OSError):
    """Replacement completed but directory durability is unknown."""


class ProfileStore(typ.Protocol):
    """Apply changes to a fresh collection while holding a writer lock."""

    def read(self) -> Records:
        """Read a detached snapshot without initializing missing storage.

        Returns
        -------
        Records
            For example, an empty dictionary before the first write.
        """
        ...

    def change(self, edit: Change) -> None:
        """Commit a single edit, for example a create that checks uniqueness."""
        ...
