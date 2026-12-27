"""Check session selection and independently observe durable execution modes."""

import contextlib
import dataclasses as dc
import os
import sqlite3
import typing as typ
from unittest import mock

import pytest

from khufu.adapters.commands.supervision import UserServices
from khufu.adapters.ledger import ledger
from khufu.application.submission import submit
from khufu.domain.ledger import Digest, LedgerError
from khufu.domain.submission import Mode, Receipt, Refusal, Session, Status
from tests.submission_fixture import ENV, MANAGER, REQUEST, seed, snapshot

if typ.TYPE_CHECKING:
    from pathlib import Path


@pytest.mark.parametrize(
    ("status", "mode"),
    [
        (Status.REACHABLE, Mode.SUPERVISED),
        (Status.ABSENT, Mode.FOREGROUND),
        (Status.UNSAFE, None),
        (Status.UNKNOWN, None),
    ],
)
def test_selection(status: Status, mode: Mode | None) -> None:
    """Only matching non-root identities may select either mode."""
    session = Session(ENV, MANAGER.uid, status)
    assert session.select(MANAGER, REQUEST) is mode, "Wrong execution policy"
    for mismatch in (
        dc.replace(session, uid=0),
        dc.replace(session, uid=MANAGER.uid + 1),
        dc.replace(session, environment=Digest.of(b"other")),
    ):
        assert mismatch.select(MANAGER, REQUEST) is None, "Unsafe owner"
    other = dc.replace(REQUEST.plan, environment=Digest.of(b"other"))
    assert session.select(MANAGER, dc.replace(REQUEST, plan=other)) is None, (
        "Cross-environment reservation"
    )


@pytest.mark.parametrize(
    ("address", "error", "status"),
    [
        ({"SYSTEMD_BUS_ADDRESS": "other"}, FileNotFoundError, Status.UNSAFE),
        ({"DBUS_SESSION_BUS_ADDRESS": "other"}, FileNotFoundError, Status.UNSAFE),
        ({"XDG_RUNTIME_DIR": "/other"}, FileNotFoundError, Status.UNSAFE),
        ({}, PermissionError, Status.UNKNOWN),
        ({}, None, Status.UNKNOWN),
        ({}, FileNotFoundError, Status.ABSENT),
    ],
)
def test_no_session(
    tmp_path: Path,
    address: dict[str, str],
    error: type[OSError] | None,
    status: Status,
) -> None:
    """A missing variable alone cannot establish absence or queue work."""
    with ledger(tmp_path) as store:
        seed(store)
        before = snapshot(tmp_path)
        with (
            mock.patch.dict(os.environ, address, clear=True),
            mock.patch.object(os, "getuid", return_value=MANAGER.uid),
            mock.patch.object(os, "lstat", side_effect=error),
        ):
            session = UserServices.session(ENV)
            observed = UserServices.probe(ENV)
        assert session.status is status, "Session evidence collapsed"
        selected = Mode.FOREGROUND if status is Status.ABSENT else None
        assert session.select(MANAGER, REQUEST) is selected, "Unsafe selection"
        assert observed is None, "Fabricated manager"
        result = submit(store, REQUEST, MANAGER, observed)
        assert result is Refusal.USER_MANAGER_UNAVAILABLE, "Unexpected dispatch"
        assert snapshot(tmp_path) == before, "Foreground execution enabled early"


def test_mode_commit(tmp_path: Path) -> None:
    """A second connection sees all three records together or none of them."""
    with ledger(tmp_path) as store, ledger(tmp_path) as reader:
        seed(store)
        job = store.new_job_id()
        with store.transaction():
            store.reserve_submission(REQUEST, job, Mode.FOREGROUND)
            assert reader.execution_mode(job) is None, "Uncommitted mode"
            assert reader.find_submission(REQUEST) is None, "Uncommitted mapping"
        assert reader.execution_mode(job) is Mode.FOREGROUND, "Missing mode"
        before = snapshot(tmp_path)
        replay = submit(reader, REQUEST, MANAGER, MANAGER)
        assert isinstance(replay, Receipt), "Lost existing receipt"
        assert replay.job.job == job, "Wrong job"
        assert not replay.created, "Duplicate dispatch"
        assert snapshot(tmp_path) == before, "Manager changed mode"


def test_mode_rollback(tmp_path: Path) -> None:
    """Failure on the mode write must roll back job and mapping."""
    with ledger(tmp_path) as store:
        seed(store)
        before = snapshot(tmp_path)
        with (
            pytest.raises(LedgerError, match="transaction failed"),
            store.transaction(),
        ):
            store.reserve_submission(REQUEST, store.new_job_id(), typ.cast("Mode", 9))
        assert snapshot(tmp_path) == before, "Partial reservation"


def test_legacy(tmp_path: Path) -> None:
    """Preserve pre-existing queued jobs without guessing ownership."""
    with ledger(tmp_path) as store:
        seed(store)
        receipt = submit(store, REQUEST, MANAGER, MANAGER)
        assert isinstance(receipt, Receipt), "Missing initial job"
        job = receipt.job.job
        assert store.execution_mode(job) is Mode.SUPERVISED, "Missing supervised mode"
    with contextlib.closing(sqlite3.connect(tmp_path / "ledger.db")) as db:
        db.execute("DROP TABLE execution_modes")
        db.execute("PRAGMA user_version=6")
    with ledger(tmp_path) as reopened:
        assert reopened.execution_mode(job) is None, "Inferred legacy ownership"
        assert reopened.find_submission(REQUEST) == (receipt.job, REQUEST.plan), (
            "Migration lost queued job"
        )
