"""Storage boundary for the host profile collection.

ProfileStore gives the application detached reads and serialized edits.
khufu.adapters.profiles.FileProfiles implements it with the document codec
in khufu.adapters.profile_codec. UnsafeStorageError signals a privacy,
integrity or size violation. IndeterminateWriteError means replacement
succeeded but directory synchronization failed. Inspect before retrying.
"""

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

        An unsafe snapshot propagates UnsafeStorageError. Other filesystem
        failures propagate OSError.

        Returns
        -------
        Records
            For example, an empty dictionary before the first write.
        """
        ...

    def change(self, edit: Change, *, create: bool = True) -> None:
        """Commit a single edit, for example a create that checks uniqueness.

        With create=False a missing directory raises MissingProfileError.
        InvalidProfileError, ConflictError and MissingProfileError propagate
        from the edit before publication. UnsafeStorageError indicates unsafe
        storage or a document outside the size limit. OSError indicates an
        I/O failure. After replacement, IndeterminateWriteError means the
        caller must reopen and inspect the record before retrying.
        """
        ...
