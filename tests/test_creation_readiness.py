"""Authenticated completion and crash recovery without production dispatch."""

import asyncio
import base64
import dataclasses as dc
import json
import secrets
import sqlite3
import typing as typ
from contextlib import closing
from unittest import mock

import pytest

from khufu.adapters.commands import creation_window as window
from khufu.adapters.ledger import ledger
from khufu.adapters.mutation_lock import EnvironmentLocks
from khufu.application import creation_job as creation
from khufu.application import lifecycle, readiness, supervision
from khufu.application.jobs import advance, recover
from khufu.domain import bootstrap as b
from khufu.domain import jobs
from khufu.domain import ledger as m
from khufu.domain.supervision import Stop, Worker
from tests.submission_fixture import snapshot
from tests.test_bootstrap import _ORIGIN, _SAMPLE
from tests.test_creation_recovery import _claim
from tests.test_creation_window import _line, _records
from tests.test_plan_storage import _inspect_files

if typ.TYPE_CHECKING:
    from pathlib import Path

    from khufu.ports.supervision import CreationStore


def _start(store: CreationStore, name: str = "preview") -> creation.Work:
    """Commit an intent for the claimed job.

    Returns
    -------
    creation.Work
        The worker inputs before observations.
    """
    owner = _claim(store, "running", name=name)
    work = creation.reconstruct(store, owner)
    job = store.lookup(m.Job, owner.attempt.job)
    assert job is not None, "Missing claim"
    creation._begin(store, work, job)
    return work


def _complete(
    root: Path,
    work: creation.Work,
    *,
    before: b.Origin = _ORIGIN,
    samples: tuple[b.Observation, b.Observation] = (_SAMPLE, _SAMPLE),
) -> b.Identity:
    """Exercise the journal adapter and two independent reads.

    Returns
    -------
    b.Identity
        The fully committed result.
    """
    owner = work.owner
    pair = window.Fences.fresh(
        _ORIGIN.backend.uid, owner.attempt.unit, owner.invocation or ""
    )
    rows = _records(pair)
    for row in rows:
        if "PODMAN_ID" in row:
            row["PODMAN_ID"] = samples[0].container
        row.update(_SYSTEMD_USER_UNIT=pair.unit, _SYSTEMD_INVOCATION_ID=pair.invocation)
    raw = b"".join(map(_line, rows))
    with mock.patch.object(window, "_read", side_effect=[_line(rows[0]), raw]):
        anchor = asyncio.run(window.confirm(pair))
        assert anchor is not None, "No anchor"
        reads = mock.AsyncMock(side_effect=samples)
        evidence = window.Evidence(anchor, "/usr/bin/podman", before, reads)
        with ledger(root) as store:
            service = creation.CreationWorker(store, EnvironmentLocks(root))
            result = asyncio.run(service.complete(work, evidence))
        assert reads.await_count == 2, "Incomplete observations"
        return result


def test_retention(tmp_path: Path) -> None:
    """Success survives worker loss, late finalization and explicit pruning."""
    with ledger(tmp_path) as store:
        work = _start(store)
        owner = work.owner
        job = owner.attempt.job
        identity = _complete(tmp_path, work)
        assert identity == b.confirm_agreement(
            work.creation, _ORIGIN, _SAMPLE, _SAMPLE
        ), "Wrong identity"
        stop = Stop("signal", "KILL", "c" * 32)
        assert supervision.finalize(
            store, owner.attempt, owner.invocation or "", stop
        ), "Finalization failed"
        record = store.lookup(m.Job, job)
        assert record is not None, "Lost job"
        assert lifecycle.resume(store, record) is jobs.State.SUCCEEDED, "Replayed work"
        assert lifecycle.prune(store, job), "Cannot retain identity"
        assert readiness.read(store, job) == identity, "Lost identity"
        with pytest.raises(jobs.TransitionError):
            creation.reconstruct(store, owner)


@pytest.mark.parametrize(
    "fault",
    [
        "UPDATE job_history SET observer=randomblob(32) WHERE step IS NOT NULL",
        "DELETE FROM events",
        "UPDATE controls SET pruned=0",
        "UPDATE workers SET invocation='aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa'",
    ],
)
def test_changed_during_reads(tmp_path: Path, fault: str) -> None:
    """The writer rechecks durable evidence after external reads."""
    with ledger(tmp_path) as store:
        work = _start(store)
        previous = window.Evidence.observe

        async def change(
            source: window.Evidence, owner: Worker
        ) -> tuple[b.Origin, b.Observation, b.Observation]:
            """Change a single fact on another connection after both observations.

            Returns
            -------
            tuple
                The original agreement.
            """
            result = await previous(source, owner)
            with closing(sqlite3.connect(tmp_path / "ledger.db")) as db, db:
                db.execute("PRAGMA foreign_keys=OFF")
                assert db.execute(fault).rowcount == 1, "Fault missed"
            return result

        with (
            mock.patch.object(window.Evidence, "observe", change),
            pytest.raises(jobs.TransitionError),
        ):
            _complete(tmp_path, work)
        assert not store.owned(
            m.Inventory, creation.request(work.creation, work.key).plan.environment
        ), "Premature inventory"


@pytest.mark.parametrize(
    "fault",
    [
        "DELETE FROM inventories",
        "UPDATE job_history SET action='failed' WHERE action='succeeded'",
        "DELETE FROM job_history",
        "UPDATE job_history SET evidence=randomblob(32) WHERE action='outcome'",
        "UPDATE readiness SET identity=x'7b7d'",
    ],
)
def test_corrupt_retention(tmp_path: Path, fault: str) -> None:
    """Readback cannot rely on an isolated readiness row."""
    with ledger(tmp_path) as store:
        work = _start(store)
        _complete(tmp_path, work)
        owner = work.owner
        assert supervision.finalize(
            store, owner.attempt, owner.invocation or "", Stop("success", "0", "e" * 32)
        ), "Finalizer"
        with closing(sqlite3.connect(tmp_path / "ledger.db")) as db, db:
            db.execute("PRAGMA foreign_keys=OFF")
            assert db.execute(fault).rowcount > 0, "Corruption missed"
        with pytest.raises(m.LedgerError):
            readiness.read(store, work.owner.attempt.job)
        with pytest.raises(m.LedgerError):
            lifecycle.prune(store, work.owner.attempt.job)
        assert store.control(work.owner.attempt.job) != "pruned", "Corruption hidden"


@pytest.mark.parametrize(
    "before",
    [
        dc.replace(_ORIGIN, absent=False),
        dc.replace(_ORIGIN, created_container="1" * 64),
        dc.replace(_ORIGIN, backend=dc.replace(_ORIGIN.backend, uid=333)),
    ],
)
def test_foreign_origin(tmp_path: Path, before: b.Origin) -> None:
    """A matching marker cannot rescue unverified provenance."""
    with ledger(tmp_path) as store:
        work = _start(store)
        previous = snapshot(tmp_path)
        with pytest.raises(b.TargetMismatchError):
            _complete(tmp_path, work, before=before)
        assert snapshot(tmp_path) == previous, "Claimed another target"


def test_rejected_marker(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """A rejected marker must not escape through diagnostics or SQLite."""
    value = secrets.token_hex(24) + '"\n☃'
    forms = (
        value.encode(),
        json.dumps(value)[1:-1].encode(),
        base64.b64encode(value.encode()),
    )
    client = _SAMPLE.client
    invalid = dc.replace(client, marker=dc.replace(client.marker, uid=value))
    with ledger(tmp_path) as store:
        work = _start(store)
        with pytest.raises(b.TargetMismatchError) as caught:
            _complete(
                tmp_path, work, samples=(_SAMPLE, dc.replace(_SAMPLE, client=invalid))
            )
        _inspect_files(tmp_path, forms, {"ledger.db", "ledger.db-wal"})
    out, err = capsys.readouterr()
    assert not any(
        form in (out + err + str(caught.value)).encode() for form in forms
    ), "Reflected marker"


@pytest.mark.parametrize("ambiguous", [False, True])
def test_late_completion(tmp_path: Path, *, ambiguous: bool) -> None:
    """Refuse late agreement after interruption or an ambiguous reply."""
    with ledger(tmp_path) as store:
        work = _start(store)
        job = store.lookup(m.Job, work.owner.attempt.job)
        assert job is not None, "Missing job"
        if ambiguous:
            creation._finish(store, work, job, 0)
        else:
            advance(store, job.job, jobs.State.INTERRUPTED)
        before = snapshot(tmp_path)
        with pytest.raises(jobs.TransitionError):
            _complete(tmp_path, work)
        assert snapshot(tmp_path) == before, "Late agreement changed outcome"


@pytest.mark.parametrize("field", ["unit", "invocation"])
def test_foreign_window(tmp_path: Path, field: str) -> None:
    """Internally coherent journal events from another service grant nothing."""
    with ledger(tmp_path) as store:
        work = _start(store)
        pair = window.Fences.fresh(
            _ORIGIN.backend.uid, work.owner.attempt.unit, work.owner.invocation or ""
        )
        foreign = dc.replace(
            pair, **{field: "foreign.service" if field == "unit" else "9" * 32}
        )
        with (
            mock.patch.object(window.Fences, "fresh", return_value=foreign),
            pytest.raises(b.TargetMismatchError),
        ):
            _complete(tmp_path, work)
        assert lifecycle.unresolved(recover(store, work.owner.attempt.job)), (
            "Consumed intent"
        )


@pytest.mark.parametrize(
    "final",
    [
        dc.replace(_SAMPLE, image_id="8" * 64),
        dc.replace(_SAMPLE, node_ca="8" * 64),
        dc.replace(
            _SAMPLE,
            client=dc.replace(_SAMPLE.client, endpoint="https://127.0.0.1:9999"),
        ),
        dc.replace(_SAMPLE, backend=dc.replace(_SAMPLE.backend, storage="9" * 64)),
    ],
)
def test_replacement(tmp_path: Path, final: b.Observation) -> None:
    """A later independent inspection can veto a matching first observation."""
    with ledger(tmp_path) as store:
        work = _start(store)
        with pytest.raises(b.TargetMismatchError):
            _complete(tmp_path, work, samples=(_SAMPLE, final))
        assert lifecycle.unresolved(recover(store, work.owner.attempt.job)), (
            "False readiness"
        )


@pytest.fixture
def completed(tmp_path: Path) -> m.Digest:
    """Commit valid readiness before independent database corruption.

    Returns
    -------
    m.Digest
        The originating job identifier for a fresh reader.
    """
    with ledger(tmp_path) as store:
        work = _start(store)
        _complete(tmp_path, work)
        return work.owner.attempt.job


def test_swapped_events(tmp_path: Path, completed: m.Digest) -> None:
    """Matching sets of events and history still require exact cross-links."""
    with ledger(tmp_path) as store:
        with closing(sqlite3.connect(tmp_path / "ledger.db")) as db, db:
            db.execute("PRAGMA foreign_keys=OFF")
            intent, outcome = db.execute(
                "SELECT event FROM job_history WHERE event NOT NULL ORDER BY sequence"
            )
            db.execute(
                "UPDATE job_history SET event=randomblob(32) WHERE action='intent'"
            )
            db.execute("UPDATE job_history SET event=? WHERE action='outcome'", intent)
            db.execute("UPDATE job_history SET event=? WHERE action='intent'", outcome)
            assert not db.execute("PRAGMA foreign_key_check").fetchall(), (
                "Broken fixture"
            )
        with pytest.raises(m.LedgerReferenceError):
            readiness.read(store, completed)


def test_identity_projection(tmp_path: Path, completed: m.Digest) -> None:
    """An oversized identity must fail before reaching the decoder."""
    with ledger(tmp_path) as store:
        with closing(sqlite3.connect(tmp_path / "ledger.db")) as db, db:
            db.execute("PRAGMA ignore_check_constraints=ON")
            # Keep the digest valid so the size check alone protects the decoder.
            resource = m.Digest.of(bytes(16_385)).value
            db.execute("PRAGMA foreign_keys=OFF")
            db.execute("UPDATE inventories SET resource=?", (resource,))
            changed = db.execute(
                "UPDATE readiness SET identity=zeroblob(16385),resource=?", (resource,)
            )
            assert not db.execute("PRAGMA foreign_key_check").fetchall(), "Lost link"
            assert changed.rowcount == 1, "Oversize identity missing"
        with (
            mock.patch("khufu.domain.identity_codec.decode") as decode,
            pytest.raises(m.LedgerReferenceError),
        ):
            readiness.read(store, completed)
        decode.assert_not_called()
