"""Verify immutable plan storage through independent SQLite connections."""

import base64
import contextlib
import dataclasses as dc
import json
import secrets
import sqlite3
import typing as typ
import urllib.parse

import pytest

from khufu.adapters import ledger_schema as schema
from khufu.adapters.ledger import ledger, read_ledger
from khufu.application.ledger import append
from khufu.domain import ledger as m
from khufu.domain.plans import MAX_PLAN_BYTES, freeze
from tests.ledger_refusal import (
    remove_mode_extensions,
    require_refusal,
)
from tests.submission_fixture import snapshot
from tests.test_plan_digest import witness
from tests.test_plan_domain import freeze_arguments

if typ.TYPE_CHECKING:
    from pathlib import Path

_ENV = m.Digest.of(b"known")
_OTHER = m.Digest.of(b"other")


@pytest.mark.parametrize("app", ["episodic", "ghillie"])
def test_scoped_replay(
    tmp_path: Path, app: str, capsys: pytest.CaptureFixture[str]
) -> None:
    """A committed plan reopens unchanged and never stores raw private settings."""
    canary = secrets.token_hex(32) + '"\n☃'
    forms = (
        canary.encode(),
        urllib.parse.quote(canary, safe="").encode(),
        json.dumps(canary)[1:-1].encode(),
        base64.b64encode(canary.encode()),
    )
    plan = freeze_arguments(witness(app), [form.decode() for form in forms])
    key = m.Plan(plan.digest, _ENV)
    with ledger(tmp_path) as writer:
        with pytest.raises(ValueError, match="Invalid plan inputs") as refusal:
            freeze(dc.replace(witness(app), settings=typ.cast("m.Digest", canary)))
        append(writer, m.Environment(_ENV), m.Environment(_OTHER))
        with pytest.raises(m.LedgerError, match="transaction required"):
            writer.save_plan(key, plan)
        with writer.transaction():
            writer.save_plan(key, plan)
            writer.save_plan(key, plan)
        with (
            pytest.raises(m.LedgerError, match="invalid plan body"),
            writer.transaction(),
        ):
            writer.save_plan(
                key, freeze(dc.replace(witness(app), application="changed"))
            )
        _inspect_files(tmp_path, forms, {"ledger.db", "ledger.db-wal", "ledger.db-shm"})
    with read_ledger(tmp_path) as observer:
        data = observer.plan_body(key)
        assert type(data) is bytes, "Mutable projection"
        assert data == plan.encoding, "Stored projection changed"
        with pytest.raises(m.LedgerError, match="unavailable plan body"):
            observer.plan_body(m.Plan(plan.digest, _OTHER))
    out, err = capsys.readouterr()
    output = (out + err + str(refusal.value)).encode()
    assert all(form not in output for form in forms), "Settings printed"


def test_exact_bound(tmp_path: Path) -> None:
    """Keep the entire canonical projection at the limit and reject one extra byte."""
    inputs = witness()
    spare = MAX_PLAN_BYTES - len(freeze(inputs).encoding)
    full = dc.replace(inputs, application=inputs.application + "x" * spare)
    plan = freeze(full)
    assert len(plan.encoding) == MAX_PLAN_BYTES, "Missed storage boundary"
    with pytest.raises(ValueError, match="storage bound"):
        freeze(dc.replace(full, application=full.application + "x"))
    key = m.Plan(plan.digest, _ENV)
    with ledger(tmp_path) as writer, writer.transaction():
        writer.insert(m.Environment(_ENV))
        writer.save_plan(key, plan)
    with read_ledger(tmp_path) as observer:
        assert observer.plan_body(key) == plan.encoding, "Projection truncated"


def test_failed_body_insert(tmp_path: Path) -> None:
    """A failure after the identity insert rolls back both rows."""
    plan = freeze(witness())
    key = m.Plan(plan.digest, _ENV)
    with ledger(tmp_path) as writer:
        with (
            pytest.raises(m.LedgerError, match="transaction failed"),
            writer.transaction(),
        ):
            writer.save_plan(key, plan)
        append(writer, m.Environment(_ENV))
        with contextlib.closing(sqlite3.connect(tmp_path / "ledger.db")) as db:
            db.execute(
                "CREATE TRIGGER stop BEFORE INSERT ON plan_bodies "
                "BEGIN SELECT RAISE(ABORT,'body refused'); END"
            )
            with (
                pytest.raises(m.LedgerError, match="transaction failed"),
                writer.transaction(),
            ):
                writer.save_plan(key, plan)
            assert not db.execute("SELECT * FROM plans").fetchall(), "Identity leaked"
            assert not db.execute("SELECT * FROM plan_bodies").fetchall(), "Body leaked"


@pytest.mark.parametrize(
    "case",
    ["oversized", "wrong", "invalid", "whitespace", "version", "nested", "missing"],
)
def test_corrupt_storage(tmp_path: Path, case: str) -> None:
    """A matching digest alone does not establish a canonical redacted body."""
    original = freeze(witness())
    data = {
        "oversized": b"x" * (MAX_PLAN_BYTES + 1),
        "wrong": freeze(witness("ghillie")).encoding,
        "invalid": b"{",
        "whitespace": original.encoding + b" ",
        "version": original.encoding.replace(
            b'"schema_version":1', b'"schema_version":true'
        ),
        "nested": original.encoding.replace(b'"image":{', b'"image":{"credential":1,'),
        "missing": b'{"schema_version":1}',
    }[case]
    assert data != original.encoding, "Mutation missed"
    digest = original.digest if case == "wrong" else m.Digest.of(data)
    identity = m.Plan(digest, _ENV)
    with ledger(tmp_path) as writer:
        append(writer, m.Environment(_ENV), identity)
    with contextlib.closing(sqlite3.connect(tmp_path / "ledger.db")) as db, db:
        db.execute("PRAGMA ignore_check_constraints=ON")
        db.execute(
            "INSERT INTO plan_bodies VALUES (?,?,?)", (digest.value, _ENV.value, data)
        )
    with (
        read_ledger(tmp_path) as observer,
        pytest.raises(m.LedgerError, match="unavailable plan body"),
    ):
        observer.plan_body(identity)


def _previous(path: Path, version: int) -> None:
    """Retain a real environment in the exact indexed prior schema."""
    with ledger(path) as writer:
        append(writer, m.Environment(_ENV))
    with contextlib.closing(sqlite3.connect(path / "ledger.db")) as db:
        if version == schema.PLAN_VERSION:
            remove_mode_extensions(db, keep_modes=True, keep_plans=True)
        else:
            remove_mode_extensions(db, keep_modes=version == schema.MODE_VERSION)
        db.execute(f"PRAGMA user_version={version}")


@pytest.mark.parametrize("version", [6, 7, 8])
def test_failed_migration(tmp_path: Path, version: int) -> None:
    """Reject the last DDL and check that all preceding changes rolled back."""
    _previous(tmp_path, version)
    before = snapshot(tmp_path)
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(schema, "READINESS", "invalid DDL")
        require_refusal(tmp_path, "migration v11 transaction failed")
    with contextlib.closing(sqlite3.connect(tmp_path / "ledger.db")) as db:
        assert db.execute("PRAGMA user_version").fetchone() == (version,), (
            "Version leaked"
        )
    assert snapshot(tmp_path) == before, "Partial migration persisted"
    with ledger(tmp_path) as writer:
        assert writer.lookup(m.Environment, _ENV), "Lost prior environment"


_OLD_CONTROLS = (
    "DROP INDEX artefacts_by_event; DROP TABLE controls;"
    "CREATE TABLE controls (job BLOB NOT NULL PRIMARY KEY REFERENCES jobs,"
    " pruned INTEGER NOT NULL CHECK(pruned IN (0,1))) STRICT;"
)
_COLLISION = (
    "DROP TABLE target_refusals; DROP TABLE readiness; DROP TABLE creation_requests; "
    "DROP TABLE execution_modes; PRAGMA user_version=7;"
)


@pytest.mark.parametrize(
    "fault",
    [
        _OLD_CONTROLS + _COLLISION,
        "PRAGMA user_version=9;",
        "DROP TABLE target_refusals;",
        "DROP TABLE target_refusals;" + schema.TARGET_REFUSALS.replace("=32", "=33"),
        "PRAGMA user_version=12;",
        "DROP TABLE local_refusals;",
        "DROP TABLE local_refusals;"
        + schema.LOCAL_REFUSALS.replace("LOCAL_ARGUMENT", "DENIED"),
        "DROP TABLE readiness;" + schema.READINESS.replace("16384", "16385"),
        "DROP TABLE creation_requests;"
        + schema.CREATION_REQUESTS.replace("UNIQUE(job,environment), ", ""),
        _COLLISION,
        "DROP INDEX artefacts_by_event;",
        "DROP TABLE plan_bodies;" + schema.PLAN_BODIES.replace("1048576", "1048577"),
        "DROP TABLE execution_modes;" + schema.MODES.replace("IN (1,2)", "IN (1,2,3)"),
    ],
)
def test_reject_ddl_drift(tmp_path: Path, fault: str) -> None:
    """Reject draft v7, isolated mode collisions and mutated current DDL."""
    path = tmp_path / "ledger.db"
    with ledger(tmp_path) as writer:
        append(writer, m.Environment(_ENV))
    with contextlib.closing(sqlite3.connect(path)) as db:
        db.executescript(fault)
        wal = tmp_path / "ledger.db-wal"
        before = path.read_bytes(), wal.read_bytes()
        for observer in (True, False):
            require_refusal(tmp_path, "unsupported ledger schema", read_only=observer)
        assert (path.read_bytes(), wal.read_bytes()) == before, "Foreign ledger changed"


@pytest.mark.parametrize("version", [6, 7, 8])
def test_migration_between_reads(tmp_path: Path, version: int) -> None:
    """Commit a competing upgrade between the marker and schema queries."""
    from khufu.adapters import ledger as adapter

    _previous(tmp_path, version)
    original = adapter.verify
    commits = []

    def advance(statement: str) -> None:
        """Run the rival only once, immediately before the schema query."""
        if "FROM sqlite_schema" in statement:
            with ledger(tmp_path) as rival:
                append(rival, m.Environment(_OTHER))
            commits.append(True)

    def verify(db: sqlite3.Connection, extension: tuple[str, ...]) -> int:
        """Interleave a real second opener during the initial inspection.

        Returns
        -------
        int
            The marker visible at the start of inspection.
        """
        patch.setattr(adapter, "verify", original)
        db.set_trace_callback(advance)
        try:
            return original(db, extension)
        finally:
            db.set_trace_callback(None)

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(adapter, "verify", verify)
        with ledger(tmp_path) as delayed:
            assert commits == [True], "Rival did not commit during inspection"
            assert delayed.lookup(m.Environment, _OTHER), "Rival writes were lost"


def _inspect_files(root: Path, forms: tuple[bytes, ...], required: set[str]) -> None:
    """Scan all present channels and require every expected file to exist."""
    files = tuple(root.glob("ledger.db*"))
    assert required <= {path.name for path in files}, "Missing live files"
    leaks = []
    for path in files:
        content = path.read_bytes()
        if any(form in content for form in forms):
            leaks.append(path.name)
    assert not leaks, f"Settings persisted in {leaks}"


@pytest.mark.parametrize("channel", ["", "-wal", "-journal"])
def test_scanner_rejects_leak(tmp_path: Path, channel: str) -> None:
    """Detect deliberate leaks in separate test-owned SQLite stores."""
    root = tmp_path / "fault"
    root.mkdir()
    target = root / "ledger.db"
    secret = secrets.token_bytes(32)
    with contextlib.closing(sqlite3.connect(target)) as db:
        if channel == "-wal":
            db.execute("PRAGMA journal_mode=WAL")
        db.execute("CREATE TABLE probe(value BLOB)")
        db.execute("INSERT INTO probe VALUES (?)", (secret,))
        db.commit()
        if channel == "-journal":
            # SQLite saves the original page until this transaction rolls back.
            db.execute("UPDATE probe SET value=NULL")
        path = root / ("ledger.db" + channel)
        assert secret in path.read_bytes(), "Fault missed the selected channel"
        with pytest.raises(AssertionError, match="Settings persisted") as leak:
            _inspect_files(root, (secret,), {path.name})
        assert repr(path.name) in str(leak.value), "Wrong channel detected"
