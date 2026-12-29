"""Verify bounded job queries, exact filters and public command examples."""

import contextlib
import sqlite3
import typing as typ
from unittest import mock

import pytest

from khufu.adapters.ledger import ledger
from khufu.adapters.ledger_reader import SQLiteReader
from khufu.application.jobs import advance
from khufu.application.ledger import append
from khufu.application.supervision import finalize
from khufu.cli.descriptors import COMMANDS
from khufu.domain.jobs import State
from khufu.domain.ledger import Digest, Environment, Job, LedgerError, Plan
from khufu.domain.supervision import Attempt, Stop, Worker
from tests.submission_fixture import ENV, REQUEST, pending_job, seed
from tests.test_jobs_commands import _call, _name
from tests.test_jobs_commands import state as state

if typ.TYPE_CHECKING:
    from pathlib import Path


def test_filter(state: Path) -> None:
    """Seek each page within one selected environment and reject cross-query reuse."""
    other = Digest.of(b"other")
    plan = Plan(Digest.of(b"other plan"), other)
    jobs = tuple(Job(Digest.of(bytes([i])), REQUEST.plan.plan, ENV) for i in range(5))
    with ledger(state) as store:
        seed(store)
        append(
            store,
            Environment(other),
            plan,
            Job(Digest.of(b"hidden"), plan.plan, other),
            *jobs,
        )
    query = ("jobs", "list", "--limit", "2", "--environment", "env_" + ENV.value.hex())
    with mock.patch.object(
        SQLiteReader, "job_page", autospec=True, side_effect=SQLiteReader.job_page
    ) as read:
        first = _call(0, *query)
        read.assert_called_once_with(mock.ANY, b"", ENV.value, 3)
    second = _call(0, *query, "--cursor", first["next_cursor"])
    third = _call(0, *query, "--cursor", second["next_cursor"])
    items = [
        item for page in [first, second, third] for item in page["result"]["items"]
    ]
    assert items == sorted(map(_name, jobs)), "Missing or foreign jobs"
    assert third["next_cursor"] is None, "Redundant continuation"
    _call(2, *query[:-1], "env_" + other.value.hex(), "--cursor", first["next_cursor"])
    _call(2, *query[:-1], "env_abc")
    with ledger(state) as store:
        append(store, Job(Digest.of(b"new"), REQUEST.plan.plan, ENV))
    _call(5, *query, "--cursor", first["next_cursor"])


def test_examples(state: Path) -> None:
    """Published jobs commands must pass validation before resource lookup."""
    commands = {
        command.path[-1]: command for command in COMMANDS if command.path[0] == "jobs"
    }
    for action in ("get", "resume", "cancel", "prune"):
        example = commands[action].examples[0]
        result = _call(4, *example)
        assert result["error"]["code"] == "JOB_NOT_FOUND", "Unusable identifier"
    listed = _call(0, *commands["list"].examples[0])
    assert listed["result"] == {"items": []}, "Unexpected matches"
    assert not (state / "ledger.db").exists(), "Example created a ledger"


@pytest.mark.parametrize(("status", "expected"), [("5", 5), ("7", 10)])
def test_worker_contention(state: Path, status: str, expected: int) -> None:
    """Only a verified lock expiry on the last invocation propagates conflict."""
    job = pending_job(state)
    attempt = Attempt(job.job)
    invocation = "e" * 32
    with ledger(state) as store:
        with store.transaction():
            store.save_worker(Worker(attempt, invocation))
        advance(store, job.job, State.RUNNING)
        assert finalize(
            store, attempt, invocation, Stop("exit-code", status, "f" * 32)
        ), "Finalizer lost"
    query = ("jobs", "get", _name(job))
    assert _call(0, *query)["result"]["state"] == "interrupted", "Observation lost"
    outcome = _call(expected, *query, "--wait")
    code = "JOB_BUSY" if expected == 5 else "JOB_INTERRUPTED"
    assert outcome["error"]["code"] == code, "Wrong wait outcome"


def test_deadlines(state: Path) -> None:
    """The shared deadline exit carries distinct observer and terminal codes."""
    job = pending_job(state)
    args = ("jobs", "get", _name(job), "--wait-timeout", "1ms")
    observer = _call(9, *args)["error"]
    assert observer["code"] == "WAIT_TIMEOUT", "Missing observer expiry"
    assert observer["retryable"], "Wait should permit reattachment"
    with ledger(state) as store:
        advance(store, job.job, State.RUNNING)
        advance(store, job.job, State.TIMED_OUT)
    terminal = _call(9, *args)["error"]
    assert terminal["code"] == "JOB_TIMED_OUT", "Lost terminal deadline"
    assert not terminal["retryable"], "Job deadline treated as observer expiry"


@pytest.mark.parametrize("environment", [None, ENV.value])
def test_query_budget(state: Path, environment: bytes | None) -> None:
    """Removing the active index must exhaust the bounded query budget."""
    jobs = sorted(
        (Digest.of(str(i).encode()) for i in range(600)), key=lambda item: item.value
    )
    with ledger(state) as store:
        seed(store)
        with store.transaction():
            for key in jobs:
                store.insert(Job(key, REQUEST.plan.plan, ENV))
            for key in jobs[:-4]:
                store.discard(key)
    with contextlib.closing(sqlite3.connect(state / "ledger.db")) as db:
        reader = SQLiteReader(db)
        with pytest.raises(LedgerError, match="invalid job window"):
            reader.job_page(b"", environment, -1)
        db.set_progress_handler(lambda: 1, 500)
        _, page = reader.job_page(b"", environment, 3)
        assert page == tuple(jobs[-4:-1]), "Missing visible rows"
        db.set_progress_handler(None, 0)
        db.execute("DROP INDEX visible_jobs")
        db.execute("DROP INDEX environment_jobs")
        db.set_progress_handler(lambda: 1, 500)
        with pytest.raises(LedgerError, match="ledger query failed"):
            reader.job_page(b"", environment, 3)


def test_invalid_window(state: Path) -> None:
    """Reject malformed pagination and environment flags even without storage."""
    before = tuple(state.parent.iterdir())
    for option, value in [
        ("--limit", "201"),
        ("--cursor", "broken"),
        ("--environment", "env_123"),
    ]:
        _call(2, "jobs", "list", option, value)
    assert tuple(state.parent.iterdir()) == before, "Invalid query changed state"
