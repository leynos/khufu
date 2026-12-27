"""One exclusive mutation scope per verified environment identity."""

import typing as typ

if typ.TYPE_CHECKING:
    import contextlib

    from khufu.domain.ledger import Digest


class LockBusyError(Exception):
    """Retryable contention before any effect, distinct from observer expiry."""


class MutationLocks(typ.Protocol):
    """Allow a verified worker to reserve its state-sensitive effect window."""

    def hold(
        self, environment: Digest, timeout: float
    ) -> contextlib.AbstractContextManager[None]:
        """Reserve until context exit, for example locks.hold(owner, 5).

        Returns
        -------
        contextlib.AbstractContextManager[None]
            An exclusive scope or a LockBusyError exception on entry.
        """
        ...
