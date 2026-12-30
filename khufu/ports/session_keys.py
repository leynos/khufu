"""Define the worker boundary for generated session credentials."""

import typing as typ

if typ.TYPE_CHECKING:
    from khufu.domain.session_keys import Pending, Receipt, Scope, Seen


class SessionWorker(typ.Protocol):
    """Operate under the target environment lock with sanitized errors."""

    def inventory(self, scope: Scope) -> Pending | Receipt | None:
        """Read durable inventory, raising on ambiguity.

        Returns
        -------
        Pending | Receipt | None
            For example, return pending for intent without an outcome.
        """
        ...

    def observe(self, scope: Scope) -> Seen | None:
        """Reauthenticate the exact target and read without retaining contents.

        Returns
        -------
        Seen | None
            None only for confirmed absence. For example, a timeout must raise.
        """
        ...

    def create(self, scope: Scope) -> Receipt:
        """Commit intent, recheck target, create once and persist the outcome.

        Returns
        -------
        Receipt
            The server response identity. For example, a competing create must
            raise without retry or adoption.
        """
        ...
