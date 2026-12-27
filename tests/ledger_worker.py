"""Execute ledger process witnesses in a fresh Python interpreter."""

import asyncio
import os
import sys
from pathlib import Path

import pytest
from cuprum import Program, ProgramCatalogue, ProjectSettings, scoped, sh

from khufu.adapters.ledger import ledger
from khufu.application.ledger import append
from khufu.domain import ledger as m


def run_writer(path: Path, *, crash: bool = False) -> None:
    """Require the writer to reach its expected commit or crash boundary."""
    # A fresh exec avoids importing multiprocessing.spawn's frozen runpy
    # inside a SlipCover-instrumented xdist worker.
    mode = "crash" if crash else "publish"
    python = Program(sys.executable)
    project = ProjectSettings("ledger-tests", (python,), (), ())
    catalogue = ProgramCatalogue(projects=[project])
    with scoped(allowlist=frozenset({python})):
        command = sh.make(python, catalogue=catalogue)(
            "-m", "tests.ledger_worker", mode, str(path)
        )
        result = asyncio.run(asyncio.wait_for(command.run(), timeout=20))
    expected = 17 if crash else 0
    if result.exit_code != expected:
        pytest.fail(f"Writer missed {mode} boundary, exit {result.exit_code}")


def _publish(path: Path) -> None:
    """Commit a graph with two events before closing the writer."""
    objects = path / "objects"
    objects.mkdir(mode=0o700)
    for payload in (b"plan", b"resource"):
        target = objects / m.Digest.of(payload).value.hex()
        target.touch(mode=0o600)
        target.write_bytes(payload)
    env, plan, job, step, resource = map(
        m.Digest.of, (b"env", b"plan", b"job", b"step", b"resource")
    )
    other = m.Digest.of(b"other")
    with ledger(path) as store:
        append(
            store,
            m.Environment(env),
            m.Plan(plan, env),
            m.Inventory(resource, env),
            m.Job(job, plan, env),
            m.Step(step, job),
            m.Event(m.Digest.of(b"first"), step, m.EventKind.INTENT),
            m.Event(m.Digest.of(b"second"), step, m.EventKind.OUTCOME),
            m.Environment(other),
            m.Inventory(other, other),
            m.Plan(other, other),
        )


def _crash(path: Path) -> None:
    """Exit during a transaction, skipping context manager cleanup."""
    with ledger(path) as db, db.transaction():
        db.insert(m.Environment(m.Digest.of(b"partial")))
        os._exit(17)


if __name__ == "__main__":
    {"publish": _publish, "crash": _crash}[sys.argv[1]](Path(sys.argv[2]))
