"""Property checks for environment and caller-key isolation at claim time."""

import asyncio
import dataclasses as dc
import inspect
import sqlite3
import tempfile
from contextlib import closing
from pathlib import Path
from unittest import mock

import hypothesis as hy
import pytest
from hypothesis import strategies as st

from khufu.adapters.ledger import ledger
from khufu.adapters.mutation_lock import EnvironmentLocks
from khufu.application import creation_job as creation
from khufu.application import lifecycle, supervision
from khufu.application.job_controls import require_claim
from khufu.domain import bootstrap as b
from khufu.domain import jobs
from khufu.domain import ledger as m
from khufu.domain import supervision as workers
from tests import test_bootstrap as views
from tests.submission_fixture import snapshot
from tests.test_creation_readiness import _complete, _start
from tests.test_creation_recovery import _claim
from tests.test_creation_submission import _deny

_NAMES = st.from_regex(r"[a-z0-9](?:[a-z0-9-]{0,47}[a-z0-9])?", fullmatch=True)


@hy.settings(max_examples=30, deadline=None)
@hy.example(["a", "a" * 49], [b"", b"\0" * 32])
@hy.given(
    st.lists(_NAMES, min_size=2, max_size=2, unique=True),
    st.lists(st.binary(max_size=64), min_size=2, max_size=2, unique=True),
)
def test_independent_scopes(names: list[str], keys: list[bytes]) -> None:
    """A matching plan never authorizes a substituted name, caller key or row."""
    key, alternate = map(m.Digest.of, keys)
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory) / "state"
        with ledger(root) as store:
            owner = _claim(store, "running", key, names[0])
            sibling = _claim(store, "running", key, names[1])
            second = _claim(store, "running", alternate, names[0])
            work = creation.reconstruct(store, owner)
            peer = creation.reconstruct(store, sibling)
            other = creation.reconstruct(store, second)
            assert work.creation.encoding == peer.creation.encoding, "Wrong witness"
            assert work.creation == other.creation, "Different request for second key"
            assert (work.key, peer.key, other.key) == (key, key, alternate), "Key drift"
            before = snapshot(root)
            for changed in (
                dc.replace(work, creation=peer.creation),
                dc.replace(work, key=other.key),
                dc.replace(work, owner=sibling),
            ):
                _deny(store, root, changed, jobs.TransitionError)
            assert snapshot(root) == before, "Substitution changed history"
            _substitute(root, owner.attempt.job, names[1])
            with pytest.raises(m.LedgerReferenceError):
                creation.reconstruct(store, owner)
            assert creation.reconstruct(store, sibling) == peer, "Damaged peer"


def _substitute(root: Path, job: m.Digest, name: str) -> None:
    """Replace only the stored name, leaving the shared fingerprint valid."""
    with closing(sqlite3.connect(root / "ledger.db")) as db, db:
        changed = db.execute(
            "UPDATE creation_requests SET name=? WHERE job=?",
            (name.encode(), job.value),
        )
        assert changed.rowcount == 1, "Missed stored name"


def _success(root: Path) -> m.Digest:
    """Finish and finalize a real reservation without running an external tool.

    Returns
    -------
    m.Digest
        An unpruned success with retained inventory.
    """
    with ledger(root) as store:
        work = _start(store)
        _complete(root, work)
        owner = work.owner
        stop = workers.Stop("success", "0", "7" * 32)
        assert supervision.finalize(
            store, owner.attempt, owner.invocation or "", stop
        ), "Not finalized"
        return owner.attempt.job


@pytest.mark.parametrize("pruned", [False, True])
def test_orphaned_inventory(tmp_path: Path, *, pruned: bool) -> None:
    """A missing readiness child cannot authorize another creation."""
    previous = _success(tmp_path)
    with ledger(tmp_path) as store:
        if pruned:
            assert lifecycle.prune(store, previous), "Lost retained fixture"
        with closing(sqlite3.connect(tmp_path / "ledger.db")) as db, db:
            db.execute("PRAGMA foreign_keys=ON")
            assert db.execute("DELETE FROM readiness").rowcount == 1, "Missing identity"
            assert db.execute("SELECT COUNT(*) FROM inventories").fetchone() == (1,), (
                "Lost resource"
            )
            assert not db.execute("PRAGMA foreign_key_check").fetchall(), "Bad fixture"
        owner = _claim(store, "running", m.Digest.of(b"later"))
        work = creation.reconstruct(store, owner)
        _deny(store, tmp_path, work, m.LedgerReferenceError)
        assert not store.steps(owner.attempt.job), "Created another intent"


def _remove_creation_rows(path: Path, *, expected_readiness: int) -> None:
    """Remove only the expected child rows and preserve the original scope."""
    with closing(sqlite3.connect(path / "ledger.db")) as db, db:
        db.execute("PRAGMA foreign_keys=ON")
        removed = db.execute("DELETE FROM readiness").rowcount
        assert removed == expected_readiness, "Unexpected readiness count"
        assert db.execute("DELETE FROM creation_requests").rowcount == 1, "No request"
        assert db.execute("SELECT COUNT(*) FROM idempotency").fetchone() == (1,), (
            "Lost scope"
        )


def test_lost_creation_rows(tmp_path: Path) -> None:
    """The original scope still identifies creation after child-row loss."""
    job = _success(tmp_path)
    _remove_creation_rows(tmp_path, expected_readiness=1)
    before = snapshot(tmp_path)
    with ledger(tmp_path) as store, pytest.raises(m.LedgerReferenceError):
        lifecycle.prune(store, job)
    assert snapshot(tmp_path) == before, "Erased evidence"


@pytest.mark.parametrize(
    "fault", ["absent", "missing-event", "changed-input", "observer"]
)
def test_before_observation(tmp_path: Path, fault: str) -> None:
    """Do not collect evidence outside the authorized intent window."""
    with ledger(tmp_path) as store:
        work = (
            creation.reconstruct(store, _claim(store, "running"))
            if fault == "absent"
            else _start(store)
        )
        job = store.lookup(m.Job, work.owner.attempt.job)
        assert job is not None, "Missing job"
        if fault == "changed-input":
            work = dc.replace(work, key=m.Digest.of(b"wrong"))
        if fault in {"missing-event", "observer"}:
            with closing(sqlite3.connect(tmp_path / "ledger.db")) as db, db:
                db.execute("PRAGMA foreign_keys=OFF")
                sql = (
                    "DELETE FROM events"
                    if fault == "missing-event"
                    else "UPDATE job_history SET observer=randomblob(32) "
                    "WHERE action='intent'"
                )
                assert db.execute(sql).rowcount == 1, "Fault missed"

        def late(
            _worker: workers.Worker,
        ) -> tuple[b.Origin, b.Observation, b.Observation]:
            """Demonstrate the risk of retroactively inserting a missing intent.

            Returns
            -------
            tuple
                Views that should never have been collected.
            """
            if fault == "absent":
                creation._begin(store, work, job)
            return views._ORIGIN, views._SAMPLE, views._SAMPLE

        source = mock.Mock(observe=mock.AsyncMock(side_effect=late))
        before = snapshot(tmp_path)
        service = creation.CreationWorker(store, EnvironmentLocks(tmp_path))
        with pytest.raises(jobs.TransitionError):
            asyncio.run(service.complete(work, source))
        source.observe.assert_not_called()
        assert snapshot(tmp_path) == before, "Retrospective completion"


def test_unpaired_readiness(tmp_path: Path) -> None:
    """Readiness alone must prevent replacement even after inventory loss."""
    previous = _success(tmp_path)
    with closing(sqlite3.connect(tmp_path / "ledger.db")) as db, db:
        db.execute("PRAGMA foreign_keys=OFF")
        assert db.execute("DELETE FROM inventories").rowcount == 1, "Lost fixture"
    with ledger(tmp_path) as store:
        claimed = _claim(store, "running", m.Digest.of(b"later"))
        work = creation.reconstruct(store, claimed)
        job = store.lookup(m.Job, previous)
        assert job is not None, "Missing first job"
        before = snapshot(tmp_path)
        with store.transaction():
            facts = store.creation_facts(job)
            assert facts.has_readiness, "Missing job evidence"
            assert facts.has_environment_readiness, "Missing target evidence"
            assert not facts.has_inventory, "Invented resource"
        _deny(store, tmp_path, work, m.LedgerReferenceError)
        assert snapshot(tmp_path) == before, "Authorized duplicate creation"


def test_early_refusal(tmp_path: Path) -> None:
    """A competing intent closes its stream before releasing the writer."""
    with ledger(tmp_path) as store:
        _start(store)
        owner = _claim(store, "running", m.Digest.of(b"rival"))
        work = creation.reconstruct(store, owner)
        with store.transaction():
            job = require_claim(store, owner)
        rivals = store.creation_rivals(job)
        before = snapshot(tmp_path)
        with mock.patch.object(store, "creation_rivals", return_value=rivals):
            _deny(store, tmp_path, work, jobs.TransitionError)
        assert inspect.isgenerator(rivals), "No stream"
        assert inspect.getgeneratorstate(rivals) == inspect.GEN_CLOSED, "Leaked cursor"
        assert snapshot(tmp_path) == before, "Lost competing evidence"
