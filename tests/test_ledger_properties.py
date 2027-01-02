"""Check storage invariants across generated identities and orderings.

Each example uses a private SQLite database. Independent queries and direct
SQLite statements distinguish codec refusals from schema enforcement.
"""

import contextlib
import sqlite3
import tempfile
from pathlib import Path

import hypothesis as hyp
import pytest
from hypothesis import strategies as st

from khufu.adapters.ledger import ledger, read_ledger
from khufu.adapters.ledger_schema import bind_digest, restore_digest
from khufu.application.ledger import append
from khufu.domain import ledger as m

_SAMPLES = hyp.settings(max_examples=12, deadline=None)
_INPUT = st.binary(min_size=1, max_size=64)


@_SAMPLES
@hyp.given(st.lists(_INPUT, min_size=7, max_size=7, unique=True))
def test_scoped_keys(values: list[bytes]) -> None:
    """The job is the payload of a scoped key, never part of its identity."""
    env, plan, first, second, scope, other, key = map(m.Digest.of, values)
    original = m.Idempotency(env, scope, key, first)
    independent = m.Idempotency(env, other, key, second)
    with tempfile.TemporaryDirectory() as root, ledger(Path(root)) as store:
        append(
            store,
            m.Environment(env),
            m.Plan(plan, env),
            m.Job(first, plan, env),
            m.Job(second, plan, env),
            original,
        )
        with pytest.raises(m.LedgerError, match="transaction failed"):
            append(store, m.Idempotency(env, scope, key, second))
        append(store, independent)
        assert store.lookup(m.Idempotency, env, scope, key) == original, (
            "Replaced owner"
        )
        assert store.lookup(m.Idempotency, env, other, key) == independent, (
            "Scope leaked"
        )


@_SAMPLES
@hyp.given(st.binary(max_size=64))
@hyp.example(bytes(32))
@hyp.example(bytes(33))
@hyp.example(bytes(31))
def test_digest_width(raw: bytes) -> None:
    """Both the decoder and the binding boundary reject malformed references."""
    with tempfile.TemporaryDirectory() as root, ledger(Path(root)) as store:
        if len(raw) == 32:
            digest = restore_digest(raw)
            assert bind_digest(digest) == raw, "Rehashed reference"
            owner = m.Environment(digest)
            append(store, owner)
            assert store.lookup(m.Environment, digest) == owner, "Lost identity"
            return
        with pytest.raises(m.LedgerError, match="invalid ledger identity"):
            restore_digest(raw)
        # Simulate a corrupted in-memory record independently of decoding.
        damaged = m.Digest.of(raw)
        object.__setattr__(damaged, "value", raw)
        with pytest.raises(m.LedgerError, match="invalid ledger identity"):
            bind_digest(damaged)
        with pytest.raises(m.LedgerError, match="invalid ledger identity"):
            append(store, m.Environment(damaged))
        with contextlib.closing(sqlite3.connect(Path(root, "ledger.db"))) as raw_db:
            rows = raw_db.execute("SELECT environment FROM environments").fetchall()
        assert not rows, "Malformed digest reached storage"


@_SAMPLES
@hyp.given(st.integers(-(2**63), 2**63 - 1).filter(lambda kind: kind not in {1, 2}))
def test_event_kind(kind: int) -> None:
    """Require the SQL check itself to reject every unknown event tag."""
    with (
        tempfile.TemporaryDirectory() as root,
        ledger(Path(root)),
        contextlib.closing(sqlite3.connect(Path(root) / "ledger.db")) as db,
        pytest.raises(sqlite3.IntegrityError, match="CHECK constraint failed"),
    ):
        db.execute(
            "INSERT INTO events(event,step,kind) VALUES (?,?,?)",
            (bytes(32), bytes(32), kind),
        )


@_SAMPLES
@hyp.given(st.lists(_INPUT, min_size=2, max_size=8, unique=True))
def test_ordering(values: list[bytes]) -> None:
    """Replay events chronologically but enumerate child references by digest."""
    job = m.Digest.of(b"job")
    refs = tuple(map(m.Digest.of, values))
    events = tuple(m.Event(ref, ref, m.EventKind.INTENT) for ref in refs)
    steps = tuple(m.Step(ref, job) for ref in refs)
    evidence = tuple(m.Artefact(ref, refs[0]) for ref in refs)
    with tempfile.TemporaryDirectory() as root:
        path = Path(root)
        with ledger(path) as writer:
            append(
                writer,
                m.Environment(job),
                m.Plan(job, job),
                m.Job(job, job, job),
                *steps,
                *events,
                *evidence,
            )
        with read_ledger(path) as reader:
            assert reader.events(job) == events, "Reordered events"
            ordered = sorted(refs, key=lambda ref: ref.value)
            assert [step.step for step in reader.steps(job)] == ordered, "Step ordering"
            assert [item.digest for item in reader.artefacts(refs[0])] == ordered, (
                "Evidence ordering"
            )
