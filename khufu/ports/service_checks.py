"""Require in-cluster sessions authenticated against the pinned binding."""

import typing as typ

if typ.TYPE_CHECKING:
    from khufu.domain.bindings import Binding


class Authenticated(typ.Protocol):
    """Expose the actual peer and credential revision after authentication."""

    @property
    def authenticated(self) -> Binding:
        """Reject failed authentication before exposing the session.

        Returns
        -------
        Binding
            Observed peer and source, for example after password authentication.
        """
        ...


class PostgresSession(Authenticated, typ.Protocol):
    """Read the identity of one in-cluster application connection."""

    def query(self, statement: str) -> tuple[str, str]:
        """Run the identity query with the application role.

        Returns
        -------
        tuple[str, str]
            Exactly one user and database pair.
        """
        ...


class CacheSession(Authenticated, typ.Protocol):
    """Keep commands on one authenticated single-primary connection."""

    def command(self, *parts: bytes) -> object:
        """Issue one command, raising on protocol or transport errors.

        Returns
        -------
        object
            A raw reply, for example bytes for PONG.
        """
        ...

    def transaction(self, commands: tuple[tuple[bytes, ...], ...]) -> tuple[bytes, int]:
        """Require MULTI, each QUEUED and EXEC on this session.

        Returns
        -------
        tuple[bytes, int]
            Two EXEC replies for GET and STRLEN after checking their types.
        """
        ...
