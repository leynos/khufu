"""Verify two independent writers converge under a test-owned IPC barrier.

Compare khufu.application.submission receipts with independent SQLite rows.
"""

import asyncio
import contextlib
import sqlite3
import sys
import typing as typ
from unittest import mock

import cuprum
import pytest

from khufu.adapters.ledger import ledger
from khufu.application.ledger import append
from khufu.domain.ledger import Digest, Plan
from tests import submission_contender
from tests.submission_fixture import ENV, REQUEST, seed, snapshot

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from pathlib import Path


async def _release(path: Path, workers: cabc.Sequence[asyncio.Task[object]]) -> None:
    """Open the barrier only when both independent callers are ready."""
    while not all((path / str(i)).exists() for i in range(2)):
        assert not any(w.done() for w in workers), "Participant exited before barrier"
        await asyncio.sleep(0.01)
    (path / "release").touch(exist_ok=False)


async def _race(path: Path, variants: tuple[str, str]) -> tuple[str, ...]:
    """Start both Python interpreters before releasing either submitter.

    A slow host can hold the winner's lock past the 500 ms busy timeout. Callers
    must retry that refusal, so each refused participant submits once more.

    Returns
    -------
    tuple[str,...]
        Captured bounded results from each independent caller.
    """
    interpreter = cuprum.Program(sys.executable)
    projects = [cuprum.ProjectSettings("submission", (interpreter,), (), ())]
    with cuprum.scoped(allowlist=frozenset({interpreter})):
        build = cuprum.sh.make(
            interpreter, catalogue=cuprum.ProgramCatalogue(projects=projects)
        )

        async def submit(side: str, variant: str) -> str:
            """Run one independent participant.

            Returns
            -------
            str
                Its single receipt or refusal.
            """
            program = ("-m", "tests.submission_contender", str(path), side, variant)
            result = await build(*program).run()
            assert result.exit_code == 0, "Participant failed"
            return (result.stdout or "").strip()

        async with asyncio.timeout(25):
            async with asyncio.TaskGroup() as group:
                workers = [
                    group.create_task(submit(str(i), item))
                    for i, item in enumerate(variants)
                ]
                await _release(path, workers)
            results = [worker.result() for worker in workers]
            for i, item in enumerate(variants):
                if results[i] == "LEDGER_BUSY 7":
                    results[i] = await submit(f"retry-{i}", item)
        return tuple(results)


@pytest.mark.parametrize("second", ["frozen", "alternate"])
def test_writers(tmp_path: Path, second: str) -> None:
    """Check both race outcomes against durable jobs and key counts."""
    for iteration in range(3):
        path = tmp_path / str(iteration)
        with ledger(path) as store:
            seed(store)
            append(store, Plan(Digest.of(b"alternate"), ENV))
        variants = ("frozen", second)
        outputs = asyncio.run(_race(path, variants))
        with contextlib.closing(sqlite3.connect(path / "ledger.db")) as db:
            ((job, plan),) = db.execute("SELECT job,plan FROM jobs")
            keys = db.execute("SELECT environment,scope,key,job FROM idempotency")
            expected = (ENV.value, REQUEST.scope.value, REQUEST.key.value, job)
            assert keys.fetchall() == [expected], "Incorrect winning scope or job"
        winner = outputs.index("created " + job.hex())
        assert plan == Digest.of(variants[winner].encode()).value, "Winner plan changed"
        loser = (
            "replayed " + job.hex() if second == "frozen" else "IDEMPOTENCY_CONFLICT 5"
        )
        assert outputs[1 - winner] == loser, "Losing writer did not converge"


def test_independent_scopes(tmp_path: Path) -> None:
    """Different operations sharing the same plan and caller key both commit."""
    with ledger(tmp_path) as store:
        seed(store)
    results = asyncio.run(_race(tmp_path, ("frozen", "environment")))
    with contextlib.closing(sqlite3.connect(tmp_path / "ledger.db")) as db:
        rows = db.execute("SELECT scope,job FROM idempotency").fetchall()
    expected = {
        Digest.of(name).value: text
        for name, text in zip(
            (b"run.create", b"environment.create"), results, strict=True
        )
    }
    actual = {scope: "created " + job.hex() for scope, job in rows}
    assert len(rows) == len(expected), "Unexpected extra reservations"
    assert actual == expected, "Cross-operation interference"
    assert len(set(results)) == 2, "Reused job across scopes"


def test_unreleased_contender(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """An abandoned barrier cannot submit or acknowledge a queued job."""
    with ledger(tmp_path) as store:
        seed(store)
    before = snapshot(tmp_path)
    clock = mock.Mock(monotonic=mock.Mock(side_effect=[0, 1, 15]))
    with mock.patch.object(submission_contender, "time", clock):
        with pytest.raises(TimeoutError):
            submission_contender.contend(tmp_path, "left", "frozen")
        clock.sleep.assert_called_once_with(0.01)
    assert (tmp_path / "left").exists(), "Contender never reached barrier"
    assert not capsys.readouterr().out, "Timed-out participant acknowledged work"
    assert snapshot(tmp_path) == before, "Barrier timeout changed the ledger"


def test_released_contender(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """Distinguish a missing plan, replay and conflict after barrier release."""
    with ledger(tmp_path) as store:
        seed(store)
        append(store, Plan(Digest.of(b"alternate"), ENV))
    (tmp_path / "release").touch()

    def assert_refusal(name: str, plan_name: str, expected: str) -> None:
        """Check the refusal and the ledger at the same barrier."""
        before = snapshot(tmp_path)
        submission_contender.contend(tmp_path, name, plan_name)
        assert capsys.readouterr().out == expected, "Wrong refusal"
        assert snapshot(tmp_path) == before, "Refusal changed the ledger"

    assert_refusal("missing", "unknown", "PLAN_NOT_FOUND 4\n")

    submission_contender.contend(tmp_path, "first", "frozen")
    with ledger(tmp_path) as reader:
        mapping = reader.find_submission(REQUEST)
        assert mapping is not None, "Acknowledged an uncommitted reservation"
        job, plan = mapping
        assert plan == REQUEST.plan, "Wrong winning plan"
    identity = job.job.value.hex()
    assert capsys.readouterr().out == f"created {identity}\n", "Wrong creation"
    committed = snapshot(tmp_path)
    submission_contender.contend(tmp_path, "repeat", "frozen")
    assert capsys.readouterr().out == f"replayed {identity}\n", "Lost replay"
    assert snapshot(tmp_path) == committed, "Replay changed the winning submission"
    assert_refusal("conflict", "alternate", "IDEMPOTENCY_CONFLICT 5\n")


def test_released_after_contention(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A busy environment submission can retry without reusing the run job."""
    with ledger(tmp_path) as writer:
        seed(writer)
        (tmp_path / "release").touch()
        submission_contender.contend(tmp_path, "run", "frozen")
        run = capsys.readouterr().out
        before = snapshot(tmp_path)
        with writer.transaction():
            submission_contender.contend(tmp_path, "busy", "environment")
        assert capsys.readouterr().out == "LEDGER_BUSY 7\n", "Lost retryable refusal"
        assert snapshot(tmp_path) == before, "Busy writer committed a job"
    submission_contender.contend(tmp_path, "retry", "environment")
    created = capsys.readouterr().out
    assert created.startswith("created "), "Retry did not reserve a job"
    assert created != run, "Run scope reused for environment"
    committed = snapshot(tmp_path)
    submission_contender.contend(tmp_path, "replay", "environment")
    replay = capsys.readouterr().out
    assert replay == created.replace("created ", "replayed "), "Retry identity lost"
    assert snapshot(tmp_path) == committed, "Duplicate mapping after contention"
