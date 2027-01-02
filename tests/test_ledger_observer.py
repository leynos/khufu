"""Check the independent observer boundary after a writer exits.

The behaviour scenario reopens an environment committed through append.
Generated inputs also verify the digest identity used for lookups.
"""

from pathlib import Path

import hypothesis as hyp
import pytest
from hypothesis import strategies as st
from pytest_bdd import given, scenario, then, when

from khufu.adapters.ledger import ledger, read_ledger
from khufu.application.ledger import append
from khufu.domain.ledger import Digest, Environment
from tests.ledger_refusal import require_refusal


@scenario("features/ledger.feature", "An observer reopens a committed environment")
def test_reopen() -> None:
    """Run the reopen scenario."""


@given("a committed environment", target_fixture="original")
def committed(tmp_path: Path) -> Environment:
    """Persist an environment.

    Returns
    -------
    Environment
        The committed row.
    """
    owner = Environment(Digest.of(b"preview"))
    with ledger(tmp_path) as store:
        append(store, owner)
    return owner


@when("an independent observer reopens the ledger", target_fixture="observed")
def read_back(tmp_path: Path, original: Environment) -> Environment | None:
    """Read through another connection.

    Returns
    -------
    Environment | None
        The stored row if present.
    """
    with read_ledger(tmp_path) as store:
        return store.lookup(Environment, original.environment)


@then("the environment identity is unchanged")
def compare(original: Environment, observed: Environment | None) -> None:
    """Require the original committed value."""
    assert observed == original, "Observer lost identity"


@hyp.given(st.binary())
def test_hash_identity(value: bytes) -> None:
    """References retain only a deterministic content hash."""
    import hashlib

    assert Digest.of(value).value == hashlib.sha256(value).digest(), (
        "Digest algorithm changed"
    )


def test_read_only(tmp_path: Path) -> None:
    """Observe committed WAL frames without writes or a checkpoint."""
    import sqlite3

    from khufu.domain import ledger as m

    ref = Digest.of(b"reader")
    owner = Environment(ref)
    with ledger(tmp_path) as writer:
        append(writer, owner)
        files = [Path(tmp_path, name) for name in ("ledger.db", "ledger.db-wal")]
        before = [p.read_bytes() for p in files]
        with read_ledger(tmp_path) as reader:
            # A reader publishes neither its settings nor a write, so both checks
            # use the private handle.
            assert reader._db.execute("PRAGMA foreign_keys").fetchone() == (1,), (
                "Reader foreign keys disabled"
            )
            assert reader.lookup(Environment, ref) == owner, "WAL frame missing"
            assert not reader.owned(m.Plan, ref), "Invented plan"
            assert not reader.events(ref), "Invented event"
            assert not reader.steps(ref), "Invented step"
            assert not reader.artefacts(ref), "Invented artefact"
            with pytest.raises(sqlite3.OperationalError, match="readonly"):
                reader._db.execute("DELETE FROM environments")
            with pytest.raises(m.LedgerError, match="ledger query failed"):
                reader.lookup(Environment)
        assert [p.read_bytes() for p in files] == before, "Observer wrote data"


def test_missing_reader(tmp_path: Path) -> None:
    """Read-only access has no authority to initialize a ledger."""
    for root in (tmp_path / "absent", tmp_path):
        require_refusal(root, "ledger missing", read_only=True)
    assert not list(tmp_path.iterdir()), "Reader created state"


@pytest.mark.parametrize(
    ("payload", "reason"),
    [(b"", "unsupported ledger settings"), (b"invalid" * 80, "ledger unavailable")],
)
def test_uninitialized_reader(tmp_path: Path, payload: bytes, reason: str) -> None:
    """Readers never initialize an empty database or replace a corrupt one."""
    path = tmp_path / "ledger.db"
    path.touch(mode=0o600)
    path.write_bytes(payload)
    require_refusal(tmp_path, reason, read_only=True)
    assert path.read_bytes() == payload, "Reader changed database"


def test_reader_requires_wal(tmp_path: Path) -> None:
    """An initialized rollback journal is not a valid observer target."""
    import contextlib
    import sqlite3

    path = tmp_path / "ledger.db"
    with ledger(tmp_path) as writer:
        append(writer, Environment(Digest.of(b"committed")))
    with contextlib.closing(sqlite3.connect(path)) as db:
        mode = db.execute("PRAGMA journal_mode=DELETE").fetchone()
        assert mode == ("delete",), "Did not enter rollback mode"
    before = path.read_bytes()
    require_refusal(tmp_path, "unsupported ledger settings", read_only=True)
    assert path.read_bytes() == before, "Reader changed journal mode"


def test_foreign_keys_unavailable(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A read-only connection must verify that the requested setting took effect."""
    import sqlite3

    def refuse_enable(
        action: int, name: str | None, value: str | None, *_details: str | None
    ) -> int:
        """Simulate a SQLite connection unable to enable foreign keys.

        Returns
        -------
        int
            Ignore the assignment while allowing a read of its actual value.
        """
        if (action, name, value) == (sqlite3.SQLITE_PRAGMA, "foreign_keys", "ON"):
            return sqlite3.SQLITE_IGNORE
        return sqlite3.SQLITE_OK

    with ledger(tmp_path) as writer:
        append(writer, Environment(Digest.of(b"configured")))
    db = sqlite3.connect(tmp_path / "ledger.db")
    db.execute("PRAGMA foreign_keys=OFF")
    db.set_authorizer(refuse_enable)
    monkeypatch.setattr(sqlite3, "connect", lambda *_args, **_kwargs: db)
    require_refusal(tmp_path, "unsupported ledger settings", read_only=True)
