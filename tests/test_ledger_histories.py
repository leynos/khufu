"""Compare immediate SQLite constraints with a generated parent-first model.

Each traversal reopens a disposable ledger. Model keys and parents are declared
independently of the adapter's table registry and SQL schema.
"""

import contextlib
import dataclasses as dc
import sqlite3
import tempfile
import typing as typ
from pathlib import Path

import hypothesis as hyp
import pytest
from hypothesis import strategies as st

from khufu.adapters import ledger as adapter
from khufu.application.ledger import append
from khufu.domain import ledger as m

if typ.TYPE_CHECKING:
    from khufu.ports.ledger import Ledger, LedgerReader


@dc.dataclass(frozen=True, slots=True)
class Row:
    """One typed insert with its exact lookup key and immediate parent."""

    record: m.Record
    key: tuple[m.Digest, ...]
    parent: m.Record | None = None

    def check(self, reader: LedgerReader, *, present: bool) -> None:
        """Check the complete value or the absence of the exact key."""
        expected = self.record if present else None
        actual = reader.lookup(type(self.record), *self.key)
        assert actual == expected, f"Wrong persisted value for {self.key}"


def _graph(namespace: bytes) -> tuple[Row, ...]:
    """Build a disjoint graph with independent branches below owner and job.

    Returns
    -------
    tuple[Row, ...]
        One row for each of the eight record kinds in a legal order.
    """
    env, scope, key, digest = (
        m.Digest.of(namespace + label)
        for label in (b"env", b"scope", b"key", b"digest")
    )
    owner = m.Environment(env)
    recipe = m.Plan(m.Digest.of(namespace + b"plan"), env)
    run = m.Job(m.Digest.of(namespace + b"job"), recipe.plan, env)
    action = m.Step(m.Digest.of(namespace + b"step"), run.job)
    intent = m.Event(m.Digest.of(namespace + b"event"), action.step, m.EventKind.INTENT)
    return (
        Row(owner, (env,)),
        Row(recipe, (recipe.plan, env), owner),
        Row(run, (run.job,), recipe),
        Row(action, (action.step,), run),
        Row(m.Inventory(digest, env), (digest, env), owner),
        Row(m.Idempotency(env, scope, key, run.job), (env, scope, key), run),
        Row(intent, (intent.event,), action),
        Row(m.Artefact(digest, intent.event), (digest, intent.event), intent),
    )


_BASE = _graph(b"committed")
_NEW = _graph(b"candidate")
type History = tuple[Row, ...]


def _legal_order(priority: History) -> History:
    """Select the earliest available row in a generated priority order.

    Returns
    -------
    History
        All rows with each parent before its children.
    """
    pending = list(priority)
    accepted: set[m.Record | None] = {None}
    ordered = []
    while pending:
        row = next(item for item in pending if item.parent in accepted)
        pending.remove(row)
        accepted.add(row.record)
        ordered.append(row)
    return tuple(ordered)


def _prefix(history: History) -> History:
    """Model the first missing or incorrectly scoped parent.

    Returns
    -------
    History
        Exactly the rows SQLite should accept before the first refusal.
    """
    known = {row.record for row in _BASE}
    for index, row in enumerate(history):
        if row.parent is not None and row.parent not in known:
            return history[:index]
        known.add(row.record)
    return history


def _metadata(directory: Path) -> tuple[int, list[tuple]]:
    """Read schema identity through an independent read-only connection.

    Returns
    -------
    tuple[int, list[tuple]]
        Version and all index declarations, including automatic indexes.
    """
    uri = (directory / "ledger.db").as_uri() + "?mode=ro"
    with contextlib.closing(sqlite3.connect(uri, uri=True)) as db:
        indexes = db.execute(
            "SELECT name,tbl_name,sql FROM sqlite_schema "
            "WHERE type='index' ORDER BY name"
        ).fetchall()
        return db.execute("PRAGMA user_version").fetchone()[0], indexes


def _attempt(writer: Ledger, history: History, expected: History) -> None:
    """Observe the actual prefix before commit or a constraint rollback."""
    inserted = []
    failure = len(expected) < len(history)
    outcome = (
        pytest.raises(m.LedgerError, match="transaction failed")
        if failure
        else contextlib.nullcontext()
    )
    with outcome, writer.transaction():
        for row in history:
            writer.insert(row.record)
            inserted.append(row)
            row.check(writer, present=True)
    assert tuple(inserted) == expected, "Wrong first refusal position"


def _exercise(history: History) -> None:
    """Require a complete commit or an unchanged original graph on reopen."""
    expected = _prefix(history)
    with tempfile.TemporaryDirectory() as root:
        path = Path(root)
        with adapter.ledger(path) as writer:
            append(writer, *(row.record for row in _BASE))
            before = _metadata(path)
            _attempt(writer, history, expected)
        assert _metadata(path) == before, "Version or indexes changed"
        with adapter.read_ledger(path) as reader:
            for row in _BASE:
                row.check(reader, present=True)
            for row in history:
                row.check(reader, present=expected == history)


# Each example commits to a real database, so host load sets its duration.
@hyp.settings(max_examples=20, deadline=None)
@hyp.given(st.permutations(_NEW), st.integers(min_value=0, max_value=len(_NEW)))
@hyp.example(list(_NEW), 6)
@hyp.example(list(reversed(_NEW)), 0)
def test_orders(priority: list[Row], position: int) -> None:
    """Exercise arbitrary orders, valid traversals and late missing parents."""
    order = _legal_order(tuple(priority))
    assert _prefix(order) == order, "Generated an invalid positive case"
    _exercise(order)
    _exercise(tuple(priority))
    missing = m.Digest.of(b"missing")
    orphan = Row(m.Step(missing, missing), (missing,), m.Job(missing, missing, missing))
    broken = (*order[:position], orphan, *order[position:])
    assert _prefix(broken) == order[:position], "Incorrect injected fault position"
    _exercise(broken)


@pytest.mark.parametrize("kind", [m.Job, m.Idempotency])
@hyp.settings(max_examples=10, deadline=None)
@hyp.given(st.permutations(_NEW))
def test_environment(kind: type[m.Job | m.Idempotency], priority: list[Row]) -> None:
    """An existing environment cannot lend authority to another graph."""
    order = _legal_order(tuple(priority))
    index = next(i for i, row in enumerate(order) if isinstance(row.record, kind))
    row = order[index]
    env = _BASE[0].key[0]
    assert isinstance(row.parent, m.Plan | m.Job), "Missing scoped parent"
    assert isinstance(row.record, m.Job | m.Idempotency), "Wrong scoped row"
    owner = dc.replace(row.parent, environment=env)
    record = dc.replace(row.record, environment=env)
    key = (
        (env, record.scope, record.key)
        if isinstance(record, m.Idempotency)
        else row.key
    )
    broken = (*order[:index], Row(record, key, owner), *order[index + 1 :])
    assert _prefix(broken) == order[:index], "Wrong ownership boundary"
    _exercise(broken)
