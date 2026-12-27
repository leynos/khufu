"""Verify two independent writers converge under a test-owned IPC barrier.

Compare khufu.application.submission receipts with independent SQLite rows.
"""

import asyncio
import contextlib
import sqlite3
import sys
import typing as typ

import cuprum
import pytest

from khufu.adapters.ledger import ledger
from khufu.application.ledger import append
from khufu.domain.ledger import Digest, Plan
from tests.submission_fixture import ENV, seed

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
        async with asyncio.timeout(25), asyncio.TaskGroup() as group:
            workers = [
                group.create_task(
                    build(
                        "-m", "tests.submission_contender", str(path), str(i), item
                    ).run()
                )
                for i, item in enumerate(variants)
            ]
            await _release(path, workers)
        results = [w.result() for w in workers]
        assert all(r.exit_code == 0 for r in results), "Participant failed"
        return tuple((r.stdout or "").strip() for r in results)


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
            assert db.execute("SELECT job FROM idempotency").fetchall() == [(job,)], (
                "Extra key or orphan"
            )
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
    assert {scope: "created " + job.hex() for scope, job in rows} == expected, (
        "Cross-operation interference"
    )
    assert len(set(results)) == 2, "Reused job across scopes"
