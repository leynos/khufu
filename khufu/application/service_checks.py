"""Verify service access with application credentials on in-cluster sessions."""

import secrets
import typing as typ

from khufu.domain.bindings import Codec

if typ.TYPE_CHECKING:
    from khufu.domain.bindings import Binding, SqlIdentity
    from khufu.ports.service_checks import CacheSession, PostgresSession

_AUTH = "SERVICE_AUTH"
_DELETE_OWN = (
    b"if redis.call('GET',KEYS[1]) == ARGV[1] then "
    b"return redis.call('DEL',KEYS[1]) else return 0 end"
)


def check_postgres(
    binding: Binding, identity: SqlIdentity, session: PostgresSession
) -> None:
    """Check the authenticated database and application role, for example Ghillie.

    Raises
    ------
    ValueError
        If either the connection or the returned identity differs.
    """
    if binding.codec is Codec.REDIS or session.authenticated != binding:
        raise ValueError(_AUTH)
    actual = session.query("SELECT current_user, current_database()")
    if actual != (identity.owner, identity.database):
        msg = "DATABASE_IDENTITY"
        raise ValueError(msg)


def _verify_value(
    session: CacheSession, key: bytes, marker: bytes, *, transactions: bool
) -> None:
    """Read the marker and, when declared, require both atomic read replies.

    Raises
    ------
    ValueError
        For a mismatched reply, for example a stale value.
    """
    if session.command(b"GET", key) != marker:
        msg = "CACHE_READ"
        raise ValueError(msg)
    if transactions:
        replies = session.transaction(((b"GET", key), (b"STRLEN", key)))
        if replies != (marker, len(marker)):
            msg = "CACHE_TRANSACTION"
            raise ValueError(msg)


def check_cache(binding: Binding, session: CacheSession, *, transactions: bool) -> None:
    """Probe the application cache using a fresh, expiring key.

    For example, a collision refuses the check without any deletion.
    An interrupted connection leaves a bounded lifetime. If a replacement
    races with cleanup, the atomic comparison preserves the new owner.

    Raises
    ------
    ValueError
        On identity, protocol, data or cleanup mismatch.
    """
    if binding.codec is not Codec.REDIS or session.authenticated != binding:
        raise ValueError(_AUTH)
    if session.command(b"PING") != b"PONG":
        msg = "CACHE_PING"
        raise ValueError(msg)
    destination = binding.destination
    scope = f"khufu:{destination.namespace}:{destination.name}"
    key = f"{scope}:{secrets.token_hex(16)}".encode()
    marker = secrets.token_bytes(32)
    if session.command(b"SET", key, marker, b"NX", b"EX", b"60") != b"OK":
        msg = "CACHE_CREATE"
        raise ValueError(msg)
    try:
        _verify_value(session, key, marker, transactions=transactions)
    finally:
        _delete_owned(session, key, marker)


def _delete_owned(session: CacheSession, key: bytes, marker: bytes) -> None:
    """Compare and delete atomically, preserving a replacement after expiry.

    Raises
    ------
    ValueError
        Unless exactly one owned key was removed, for example after expiry.
    """
    deleted = session.command(b"EVAL", _DELETE_OWN, b"1", key, marker)
    if type(deleted) is not int or deleted != 1:
        msg = "CACHE_CLEANUP"
        raise ValueError(msg)
