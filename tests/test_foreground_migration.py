"""Protect legacy ownership and image receipts through failure and retry."""

import sqlite3
import typing as typ
from contextlib import closing
from unittest import mock

import pytest

from khufu.adapters import frozen, ledger_schema
from khufu.adapters.ledger import ledger, read_ledger
from khufu.domain.ledger import LedgerError
from khufu.domain.submission import Mode
from tests import job_fixture as graph
from tests.image_fixture import OWNER, run_build
from tests.ledger_refusal import (
    remove_mode_extensions,
    remove_worker_extensions,
    require_refusal,
)
from tests.submission_fixture import pending_job, snapshot
from tests.test_image_receipts import staged as staged

if typ.TYPE_CHECKING:
    from pathlib import Path


@pytest.mark.parametrize("version", [3, 6, 7])
def test_mode_upgrade(tmp_path: Path, staged: frozen.Frozen, version: int) -> None:
    """Fail the last DDL after earlier upgrades and preserve typed evidence."""
    root = tmp_path / "db"
    expected = None
    with ledger(root) as store:
        if version >= ledger_schema.IMAGE_VERSION:
            identity = "sha256:" + "f" * 64
            with mock.patch.object(frozen.Frozen, "build", return_value=identity):
                assert run_build(store, root, staged) == identity, (
                    "Image receipt not written"
                )
            expected = store.image_receipt(graph.JOB, graph.STEP, staged.plan.attempt)
            assert expected, "No image evidence"
            with store.transaction():
                store.request_cancel(graph.JOB)
        history = store.history(graph.JOB)
        assert history, "Missing worker history"
    with closing(sqlite3.connect(root / "ledger.db")) as db, db:
        remove_mode_extensions(db, keep_modes=version == ledger_schema.MODE_VERSION)
        if version == ledger_schema.WORKER_VERSION:
            remove_worker_extensions(db)
        db.execute(f"PRAGMA user_version={version}")
    before = snapshot(root)
    require_refusal(root, "unsupported ledger settings", read_only=True)
    fault = "MODES" if version == ledger_schema.WORKER_VERSION else "PLAN_BODIES"
    with mock.patch.object(ledger_schema, fault, "invalid DDL"):
        require_refusal(root, "^ledger migration v10 transaction failed$")
    assert snapshot(root) == before, "Failed upgrade leaked changes"
    with ledger(root) as recovered:
        assert recovered.worker(graph.JOB) == OWNER, "Worker lost"
        assert recovered.history(graph.JOB) == history, "History changed"
        assert recovered.cancelling(graph.JOB) == (expected is not None), (
            "Cancellation changed"
        )
        receipt = recovered.image_receipt(graph.JOB, graph.STEP, staged.plan.attempt)
        assert receipt == expected, "Image evidence changed"
    with read_ledger(root) as observer:
        mode = Mode.SUPERVISED if version == ledger_schema.MODE_VERSION else None
        assert observer.execution_mode(graph.JOB) is mode, "Changed ownership"
        observed = observer.image_receipt(graph.JOB, graph.STEP, staged.plan.attempt)
        assert observed == expected, "Observer lost migrated image evidence"
        assert not hasattr(observer, "save_image"), "Observer has write access"


def test_invalid_mode(tmp_path: Path) -> None:
    """Corrupt storage cannot authorize either service or foreground work."""
    job = pending_job(tmp_path)
    with read_ledger(tmp_path) as reader:
        assert reader.execution_mode(job.job) is Mode.SUPERVISED, "Missing mode"
    with closing(sqlite3.connect(tmp_path / "ledger.db")) as db, db:
        db.execute("PRAGMA ignore_check_constraints=ON")
        assert db.execute("UPDATE execution_modes SET mode=9").rowcount == 1, (
            "Fault missed"
        )
    with (
        read_ledger(tmp_path) as reader,
        pytest.raises(LedgerError, match="invalid execution mode"),
    ):
        reader.execution_mode(job.job)


def test_refuse_development_shape(tmp_path: Path) -> None:
    """Refuse the obsolete mode-only version four without rewriting it."""
    pending_job(tmp_path)
    with closing(sqlite3.connect(tmp_path / "ledger.db")) as db, db:
        remove_mode_extensions(db, keep_modes=True)
        remove_worker_extensions(db)
        db.execute("PRAGMA user_version=4")
    before = snapshot(tmp_path)
    require_refusal(tmp_path, "unsupported ledger schema")
    assert snapshot(tmp_path) == before, "Reinterpreted a development ledger"
