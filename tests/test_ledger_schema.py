"""Probe the actual on-disk schema, with independent column expectations."""

import contextlib
import sqlite3
import typing as typ

import pytest

from khufu.adapters.ledger import ledger
from tests.ledger_refusal import require_refusal

if typ.TYPE_CHECKING:
    from pathlib import Path

COLUMNS = {
    "environments": "environment",
    "plans": "plan environment",
    "jobs": "job plan environment",
    "steps": "step job",
    "inventories": "resource environment",
    "idempotency": "environment scope key job",
    "events": "sequence event step kind",
    "artefacts": "digest event",
}


def test_schema(tmp_path: Path) -> None:
    """Reject extra storage fields even when their names sound harmless."""
    with (
        ledger(tmp_path),
        contextlib.closing(sqlite3.connect(tmp_path / "ledger.db")) as db,
    ):
        assert db.execute("pragma user_version").fetchone() == (1,), (
            "Incorrect schema version"
        )
        assert db.execute("pragma journal_mode").fetchone() == ("wal",), "WAL disabled"
        actual = {
            name: " ".join(
                r[1] for r in db.execute("select * from pragma_table_info(?)", (name,))
            )
            for (name,) in db.execute(
                "select name from sqlite_schema where type='table'"
            )
        }
        assert actual == COLUMNS, "Column allowlist violated"


@pytest.mark.parametrize("version", [0, 1, 2, -1])
def test_foreign_database(tmp_path: Path, version: int) -> None:
    """Refuse foreign databases without changing journal mode."""
    path = tmp_path / "ledger.db"
    path.touch(mode=0o600)
    with contextlib.closing(sqlite3.connect(path)) as db:
        db.execute("create table sentinel(value)")
        db.execute(f"pragma user_version={version}")
    before = path.read_bytes()
    require_refusal(path.parent, "unsupported ledger schema")
    assert path.read_bytes() == before, "Foreign file mutated"
    with contextlib.closing(sqlite3.connect(path)) as reopened:
        assert reopened.execute("pragma user_version").fetchone() == (version,), (
            "Schema version changed"
        )


def test_partial_migration(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Fail the second DDL statement, then reopen and restore the old schema."""
    from khufu.adapters import ledger_schema as adapter

    path = tmp_path / "ledger.db"
    path.touch(mode=0o600)
    backup = tmp_path / "backup"
    with (
        contextlib.closing(sqlite3.connect(path)) as original,
        contextlib.closing(sqlite3.connect(backup)) as copy,
    ):
        original.backup(copy)
    statements = iter(["CREATE TABLE partial(x)", "invalid ddl"])
    with monkeypatch.context() as patch:
        patch.setattr(adapter._Table, "ddl", lambda _: next(statements))
        require_refusal(tmp_path, "transaction failed")
    assert not list(statements), "Second schema statement never attempted"
    with (
        contextlib.closing(sqlite3.connect(path)) as restored,
        contextlib.closing(sqlite3.connect(backup)) as source,
    ):
        assert restored.execute("pragma user_version").fetchone() == (0,), (
            "Version advanced after failure"
        )
        assert restored.execute("select name from sqlite_schema").fetchall() == [], (
            "Partial DDL persisted"
        )
        source.backup(restored)
    with ledger(tmp_path) as store:
        assert store is not None, "Restored ledger failed to open"
