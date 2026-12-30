"""Check authenticated service protocol traces and failure recovery."""

import dataclasses as dc

import pytest
from pytest_bdd import given, scenario, then, when

from khufu.application.service_checks import check_cache, check_postgres
from khufu.domain.bindings import Binding, Codec, Destination, Origin, SqlIdentity

SOURCE = Origin("local", "app-pg-app", "uid", "3")
DEST = Destination("local", "app", "DATABASE_URL", "worker")
PG = Binding(SOURCE, DEST, Codec.ASYNCPG, "app-pg-rw.local.svc")
CACHE = Binding(
    dc.replace(SOURCE, name="app-valkey-auth"),
    dc.replace(DEST, key="VALKEY_URL"),
    Codec.REDIS,
    "app-valkey.local.svc",
)


@dc.dataclass(slots=True)
class Session:
    """Expose raw replies and record operations on one authenticated session."""

    authenticated: Binding
    fault: str = ""
    calls: list[tuple[bytes, ...]] = dc.field(default_factory=list)
    value: bytes = b""

    def query(self, statement: str) -> tuple[str, str]:
        """Require both PostgreSQL identity columns.

        Returns
        -------
        tuple[str, str]
            Effective application user and database.
        """
        expected = "SELECT current_user, current_database()"
        assert statement == expected, "identity check changed"
        return ("owner", "other" if self.fault else "app")

    def command(self, *parts: bytes) -> object:
        """Simulate the single-key operations on this connection.

        Returns
        -------
        object
            A raw protocol response.

        Raises
        ------
        AssertionError
            On an undeclared command.
        """
        self.calls.append(parts)
        match parts:
            case (b"PING",):
                return b"NOAUTH" if self.fault == "ping" else b"PONG"
            case (b"SET", _, value, b"NX", b"EX", b"60"):
                if self.fault == "collision":
                    return None
                self.value = value
                return b"OK"
            case (b"GET", _):
                return None if self.fault == "read" else self.value
            case (b"EVAL", script, b"1", _, marker):
                assert marker == self.value, "wrong cleanup owner"
                assert b"ARGV[1]" in script, "unconditional delete"
                return 0 if self.fault == "cleanup" else 1
            case _:
                msg = "unexpected command"
                raise AssertionError(msg)

    def transaction(self, commands: tuple[tuple[bytes, ...], ...]) -> tuple[bytes, int]:
        """Check commands queued for one MULTI and EXEC pair.

        Returns
        -------
        tuple[bytes, int]
            The value and length from the same atomic read.
        """
        key = self.calls[1][1]
        assert commands == ((b"GET", key), (b"STRLEN", key)), "wrong transaction"
        self.calls.append((b"EXEC", key))
        return self.value, -1 if self.fault == "transaction" else len(self.value)


def test_postgres() -> None:
    """Accept only the intended binding, role and database."""
    sql = SqlIdentity("app", "owner")
    check_postgres(PG, sql, Session(PG))
    with pytest.raises(ValueError, match="DATABASE_IDENTITY"):
        check_postgres(PG, sql, Session(PG, "wrong"))
    with pytest.raises(ValueError, match="SERVICE_AUTH"):
        check_postgres(PG, sql, Session(CACHE))


def test_cache() -> None:
    """Require distinct scoped keys, a checked transaction and conditional cleanup."""
    runs = [Session(CACHE), Session(CACHE)]
    for session in runs:
        check_cache(CACHE, session, transactions=True)
        operations = [call[0] for call in session.calls]
        expected = [b"PING", b"SET", b"GET", b"EXEC", b"EVAL"]
        assert operations == expected, "trace changed"
        key = session.calls[1][1]
        assert key.startswith(b"khufu:local:app:"), "missing namespace"
        assert session.calls[-1][3] == key, "wrong cleanup target"
    assert runs[0].calls[1][1] != runs[1].calls[1][1], "reused probe key"


def test_plain_cache() -> None:
    """Skip a transaction only when it was not declared."""
    session = Session(CACHE)
    check_cache(session.authenticated, session, transactions=False)
    operations = [call[0] for call in session.calls]
    assert operations == [b"PING", b"SET", b"GET", b"EVAL"], "wrong checks"


@pytest.mark.parametrize("fault", ["read", "transaction", "cleanup"])
def test_failed_checks(fault: str) -> None:
    """Require cleanup even when evidence after creation is incomplete."""
    session = Session(CACHE, fault)
    with pytest.raises(ValueError, match=f"CACHE_{fault.upper()}"):
        check_cache(CACHE, session, transactions=True)
    assert session.calls[-1][0] == b"EVAL", "cleanup not reached"


def test_no_auth() -> None:
    """A working unauthenticated service must never authorize writes."""
    with pytest.raises(ValueError, match="SERVICE_AUTH"):
        check_cache(CACHE, Session(PG), transactions=True)
    session = Session(CACHE, "ping")
    with pytest.raises(ValueError, match="CACHE_PING"):
        check_cache(CACHE, session, transactions=True)
    assert session.calls == [(b"PING",)], "wrote after refusal"


@scenario("features/service_checks.feature", "Existing key")
def test_collision() -> None:
    """Never remove an existing value."""


@given("a key already exists", target_fixture="occupied")
def existing_key() -> Session:
    """Make exclusive creation fail.

    Returns
    -------
    Session
        Controlled collision.
    """
    return Session(CACHE, "collision")


@when("the cache probe runs")
def probe(occupied: Session) -> None:
    """Require the dedicated collision outcome."""
    with pytest.raises(ValueError, match="CACHE_CREATE"):
        check_cache(CACHE, occupied, transactions=True)


@then("the probe refuses without deleting the key")
def preserved(occupied: Session) -> None:
    """Require a real attempt and no destructive follow-up."""
    operations = [call[0] for call in occupied.calls]
    assert operations == [b"PING", b"SET"], "unexpected cleanup"


def test_mutated_transaction() -> None:
    """Prove the session rejects a transaction bound to another key."""
    session = Session(CACHE)
    check_cache(CACHE, session, transactions=True)
    key = session.calls[1][1]
    with pytest.raises(AssertionError, match="wrong transaction"):
        session.transaction(((b"GET", key), (b"STRLEN", b"other")))
