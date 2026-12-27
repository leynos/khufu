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
        assert db.execute("pragma user_version").fetchone() == (5,), (
            "Incorrect schema version"
        )
        assert db.execute("pragma journal_mode").fetchone() == ("wal",), "WAL disabled"
        tables = dict(
            db.execute("SELECT name,sql FROM sqlite_schema WHERE type='table'")
        )
        assert tables.pop("image_receipts").endswith(" STRICT"), "Untyped image data"
        expected_images = {
            "job": "BLOB",
            "step": "BLOB",
            "attempt": "BLOB",
            "fingerprint": "TEXT",
            "nonce": "TEXT",
            "name": "TEXT",
            "platform": "TEXT",
            "recipe": "TEXT",
            "arguments": "BLOB",
            "phase": "TEXT",
            "identity": "TEXT",
            "exit_code": "INTEGER",
        }
        columns = db.execute("PRAGMA table_xinfo(image_receipts)")
        assert dict(row[1:3] for row in columns) == expected_images, (
            "Image schema drift"
        )
        assert tables.pop("controls").endswith(" STRICT"), "Control type drift"
        assert [row[1:3] for row in db.execute("PRAGMA table_xinfo(controls)")] == [
            ("job", "BLOB"),
            ("pruned", "INTEGER"),
        ], "Unexpected control fields"
        _check_history(db, tables.pop("job_history"))
        assert tables.pop("workers").endswith(" STRICT"), "Worker type drift"
        expected_workers = [
            ("job", "BLOB", 1, None, 1, 0),
            ("attempt", "INTEGER", 1, None, 2, 0),
            ("invocation", "TEXT", 0, None, 0, 0),
            ("denied", "INTEGER", 1, None, 0, 0),
            ("finalized", "INTEGER", 1, None, 0, 0),
            ("result", "TEXT", 0, None, 0, 0),
            ("status", "TEXT", 0, None, 0, 0),
        ]
        assert [
            row[1:] for row in db.execute("PRAGMA table_xinfo(workers)")
        ] == expected_workers, "Worker declarations changed"
        assert tables.keys() == COLUMNS.keys(), "Table allowlist violated"
        for name, fields in COLUMNS.items():
            rows = db.execute("SELECT * FROM pragma_table_xinfo(?)", (name,))
            actual = [row[1:] for row in rows]
            expected = _declarations(name, fields, tables[name])
            assert actual == expected, "Column declaration drift"


def _check_history(db: sqlite3.Connection, ddl: str) -> None:
    """Check optional version 2 fields and digest bounds including foreign keys."""
    rows = db.execute("SELECT * FROM pragma_table_xinfo('job_history')")
    actual = [row[1:] for row in rows]
    expected = [
        ("sequence", "INTEGER", 0, None, 1, 0),
        ("job", "BLOB", 1, None, 0, 0),
        ("action", "TEXT", 1, None, 0, 0),
        ("step", "BLOB", 0, None, 0, 0),
        ("attempt", "BLOB", 0, None, 0, 0),
        ("event", "BLOB", 0, None, 0, 0),
        ("effect", "INTEGER", 0, None, 0, 0),
        ("inputs", "BLOB", 0, None, 0, 0),
        ("observer", "BLOB", 0, None, 0, 0),
        ("retry", "INTEGER", 0, None, 0, 0),
        ("recovery", "INTEGER", 0, None, 0, 0),
        ("result", "INTEGER", 0, None, 0, 0),
        ("evidence", "BLOB", 0, None, 0, 0),
    ]
    assert actual == expected, "History declaration drift"
    assert ddl.endswith(" STRICT"), "History type enforcement disabled"
    for field in ("attempt", "inputs", "observer", "evidence"):
        assert f"CHECK(length({field})=32)" in ddl, "Unbounded history digest"
    refs = db.execute("SELECT * FROM pragma_foreign_key_list('job_history')")
    targets = {row[3]: (row[2], row[4]) for row in refs}
    assert targets == {
        "job": ("jobs", None),
        "step": ("steps", None),
        "event": ("events", "event"),
    }, "History lost its typed references"


def _declarations(
    name: str, fields: str, ddl: str
) -> list[tuple[str, str, int, None, int, int]]:
    """Check key and value constraints independently.

    Returns
    -------
    list[tuple[str, str, int, None, int, int]]
        Allowed name, type, nullability, default, key position and hidden flag.
    """
    columns = fields.split()
    widths = {"plans": 2, "inventories": 2, "idempotency": 3, "artefacts": 2}
    expected = []
    for index, field in enumerate(columns, 1):
        key = index if index <= widths.get(name, 1) else 0
        kind = "INTEGER" if field in {"sequence", "kind"} else "BLOB"
        expected.append((field, kind, int(field != "sequence"), None, key, 0))
        if kind == "BLOB":
            assert f"CHECK(length({field})=32)" in ddl, "Unbounded digest"
    if name == "events":
        assert "CHECK(kind IN (1,2))" in ddl, "Open event vocabulary"
    assert ddl.endswith(" STRICT"), "SQLite type enforcement disabled"
    return expected


@pytest.mark.parametrize("version", [0, 1, 2, 3, -1])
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
        require_refusal(tmp_path, "^ledger migration v5 transaction failed$")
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


def test_unreadable_database(tmp_path: Path) -> None:
    """A corrupt SQLite header is refused without replacing recoverable bytes."""
    path = tmp_path / "ledger.db"
    path.touch(mode=0o600)
    original = b"invalid header" * 64
    path.write_bytes(original)
    require_refusal(path.parent, "^ledger unavailable$")
    assert path.read_bytes() == original, "Corrupt database overwritten"
    assert list(tmp_path.iterdir()) == [path], "Unexpected recovery files"


def test_wal_unavailable(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """SQLite's memory journal cannot meet durable storage guarantees."""
    root = tmp_path / "fresh"
    with (
        contextlib.closing(sqlite3.connect(":memory:")) as memory,
        monkeypatch.context() as patch,
    ):
        patch.setattr(sqlite3, "connect", lambda *args, **kwargs: memory)
        require_refusal(root, "unsupported ledger settings")
    assert (root / "ledger.db").stat().st_size == 0, "Migrated without WAL"


def test_concurrent_initializer(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A competing first opener may commit between inspection and reservation."""
    from khufu.adapters import ledger as adapter
    from khufu.application.ledger import append
    from khufu.domain import ledger as model

    original = adapter.verify
    owner = model.Environment(model.Digest.of(b"first"))

    def interleave(db: sqlite3.Connection, extension: tuple[str, ...]) -> int:
        """Publish after the original empty read.

        Returns
        -------
        int
            The first opener's stale schema version.
        """
        version = original(db, extension)
        assert version == 0, "Expected an empty database"
        monkeypatch.setattr(adapter, "verify", original)
        with ledger(tmp_path) as other:
            append(other, owner)
        return version

    monkeypatch.setattr(adapter, "verify", interleave)
    with ledger(tmp_path) as delayed:
        row = delayed.lookup(model.Environment, owner.environment)
        assert row == owner, "Competing migration lost committed state"


def test_complete_record_mapping() -> None:
    """Every member of the closed record union needs its own storage table."""
    from khufu.adapters.ledger_schema import TABLES
    from khufu.domain.ledger import Record

    kinds = typ.get_args(Record.__value__)
    assert kinds, "Record union was empty"
    assert TABLES.keys() == set(kinds), "Incomplete record mapping"
    names = {table.name for table in TABLES.values()}
    assert len(names) == len(kinds), "Two records share a table"


def test_control_migration(tmp_path: Path) -> None:
    """Upgrade a v3 ledger without removing the pre-existing job identity."""
    from tests.job_fixture import JOB, enqueue

    with ledger(tmp_path) as store:
        enqueue(store)
    with contextlib.closing(sqlite3.connect(tmp_path / "ledger.db")) as db, db:
        db.execute("DROP TABLE image_receipts")
        db.execute("DROP TABLE controls")
        db.execute("PRAGMA user_version=3")
    with ledger(tmp_path) as updated:
        assert updated.job_ids() == (JOB,), "lost legacy job"
        assert not updated.cancelling(JOB), "invented cancellation"
        assert updated.control(JOB) is None, "invented control marker"
