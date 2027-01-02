"""Check indexed recovery of event evidence in the version 1 ledger.

Observe actual SQLite queries from the read-only adapter. Use independent
database connections to simulate a missing or misordered recovery index.
"""

import contextlib
import sqlite3
import typing as typ

import pytest

from khufu.adapters.ledger import ledger, read_ledger
from khufu.application.ledger import append
from khufu.domain import ledger as m
from tests.ledger_refusal import require_refusal

if typ.TYPE_CHECKING:
    from pathlib import Path


def _seed(tmp_path: Path) -> tuple[m.Digest, m.Digest, tuple[m.Artefact, ...]]:
    """Create events with shared content, no content and unrelated evidence.

    Returns
    -------
    tuple
        Populated and empty event identities plus the expected selected rows.
    """
    env, plan, job, step, selected, empty, other = map(
        m.Digest.of, (bytes([i]) for i in range(7))
    )
    refs = sorted(
        (m.Digest.of(b"first"), m.Digest.of(b"second")), key=lambda ref: ref.value
    )
    expected = tuple(m.Artefact(ref, selected) for ref in refs)
    with ledger(tmp_path) as writer:
        append(
            writer,
            m.Environment(env),
            m.Plan(plan, env),
            m.Job(job, plan, env),
            m.Step(step, job),
            *(
                m.Event(event, step, m.EventKind.INTENT)
                for event in (selected, empty, other)
            ),
            *reversed(expected),
            m.Artefact(refs[0], other),
            *(m.Artefact(m.Digest.of(str(i).encode()), other) for i in range(512)),
        )
    return selected, empty, expected


def test_event_search(tmp_path: Path) -> None:
    """Recover only selected evidence in digest order with one search per event."""
    selected, empty, expected = _seed(tmp_path)
    with read_ledger(tmp_path) as reader:
        queries: list[str] = []
        # Query plans have no public method, so this test uses the private handle.
        reader._db.set_trace_callback(queries.append)
        assert reader.artefacts(selected) == expected, "Incorrect evidence or ordering"
        assert not reader.artefacts(empty), "Another event leaked evidence"
        reader._db.set_trace_callback(None)
        assert len(queries) == 2, "Expected one query per event"
        for query in queries:
            rows = reader._db.execute(" ".join(("EXPLAIN QUERY PLAN", query)))
            details = [row[3] for row in rows]
            assert any(
                "SEARCH" in detail and "artefacts_by_event" in detail
                for detail in details
            ), f"Unindexed recovery: {details}"
            assert not any("TEMP B-TREE" in detail for detail in details), (
                "Evidence requires an extra sort"
            )


@pytest.mark.parametrize("reverse", [False, True])
def test_index_drift(tmp_path: Path, *, reverse: bool) -> None:
    """Refuse an absent or reversed index without repairing a prior database."""
    path = tmp_path / "ledger.db"
    with ledger(tmp_path), contextlib.closing(sqlite3.connect(path)) as db:
        columns = db.execute("PRAGMA index_info(artefacts_by_event)")
        assert [row[2] for row in columns] == ["event", "digest"], (
            "Wrong index key order"
        )
        db.execute("DROP INDEX artefacts_by_event")
        if reverse:
            db.execute("CREATE INDEX artefacts_by_event ON artefacts(digest,event)")
    before = path.read_bytes()
    for read_only in (True, False):
        require_refusal(tmp_path, "unsupported ledger schema", read_only=read_only)
        assert path.read_bytes() == before, "Schema drift was silently repaired"


def test_index_creation_rollback(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A failure after creating the tables must leave version zero intact."""
    from khufu.adapters import ledger as adapter

    with monkeypatch.context() as patch:
        patch.setattr(
            adapter, "ARTEFACT_INDEX", "CREATE INDEX invalid ON artefacts(absent)"
        )
        require_refusal(tmp_path, reason=r"^ledger migration v1 transaction failed$")
    with contextlib.closing(sqlite3.connect(tmp_path / "ledger.db")) as db:
        assert db.execute("PRAGMA user_version").fetchone() == (0,), (
            "Published incomplete schema"
        )
        assert not db.execute("SELECT name FROM sqlite_schema").fetchall(), (
            "Partial tables persisted"
        )
    with ledger(tmp_path) as writer:
        assert not writer.artefacts(m.Digest.of(b"empty")), (
            "Retry found unexpected evidence"
        )
