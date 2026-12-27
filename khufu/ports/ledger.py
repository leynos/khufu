"""Transactional record storage required by the ledger service."""

import typing as typ

if typ.TYPE_CHECKING:
    import contextlib

    from khufu.domain.ledger import Digest, Event, Inventory, Plan, Record


class Ledger(typ.Protocol):
    """Expose one transaction at a time per connection."""

    def transaction(self) -> contextlib.AbstractContextManager[None]:
        """Begin a write unit.

        Returns
        -------
        contextlib.AbstractContextManager[None]
            Commit on success and roll back on failure.
        """
        ...

    def insert(self, record: Record) -> None:
        """Append a record within a transaction."""
        ...

    def lookup[T: Record](self, kind: type[T], *identity: Digest) -> T | None:
        """Read a record by its primary identity.

        Returns
        -------
        T | None
            The requested row if present.
        """
        ...

    def owned[T: (Plan, Inventory)](
        self, kind: type[T], environment: Digest
    ) -> tuple[T, ...]:
        """Enumerate scoped references, for example store.owned(Plan, owner).

        Returns
        -------
        tuple[T, ...]
            Plans or resources in digest order.
        """
        ...

    def events(self, job: Digest) -> tuple[Event, ...]:
        """Read scoped events.

        Returns
        -------
        tuple[Event, ...]
            Related records in stable order.
        """
        ...
