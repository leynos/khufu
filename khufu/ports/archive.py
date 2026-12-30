"""Connect supervised transfer ownership to the private filesystem adapter.

The journal records only digest commitments. File descriptors and directory
names stay with the transfer adapter and never enter the application service.
"""

import typing as typ

if typ.TYPE_CHECKING:
    import contextlib

    from khufu.domain.image_export import TransferStatus
    from khufu.domain.image_receipts import ImageReceipt
    from khufu.domain.jobs import Intent
    from khufu.domain.ledger import Digest


class Journal(typ.Protocol):
    """Persist the three transfer boundaries of an authenticated attempt."""

    def reserve(self, scope: Digest, marker: Digest) -> Intent:
        """Commit before the file has a name.

        Returns
        -------
        Intent
            A durable declaration for cleanup after worker loss.
        """
        ...

    def evidence(self, intent: Intent, value: Digest) -> None:
        """Retain a fact such as the completed archive digest."""
        ...

    def complete(self, intent: Intent) -> None:
        """Confirm the file is absent after cleanup."""
        ...


class Transfer(typ.Protocol):
    """Represent a single-use archive attached to a verified build."""

    job: Digest
    build: ImageReceipt

    def publish(
        self, journal: Journal, invocation: str
    ) -> contextlib.AbstractContextManager[TransferStatus]:
        """Reserve and publish the archive under the environment lock.

        Returns
        -------
        contextlib.AbstractContextManager[TransferStatus]
            The first failure observed in this private transfer window.
        """
        ...

    def resolve(self, journal: Journal, invocation: str, intent: Intent) -> bool:
        """Make one cleanup attempt without exporting again.

        Returns
        -------
        bool
            True only after recording verified absence.
        """
        ...
