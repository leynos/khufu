"""Creation records preserve the indexed application-plan schema."""

import sqlite3
from contextlib import closing
from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import strategies as st
from pytest_bdd import given as bdd_given
from pytest_bdd import scenario, then, when

from khufu.adapters.creation_records import restore_creation
from khufu.adapters.ledger import ledger, read_ledger
from khufu.application import creation_job as creation
from khufu.application import readiness
from khufu.application.creation_job import request
from khufu.application.ledger import append
from khufu.domain import environment, identity_codec, jobs
from khufu.domain import ledger as m
from khufu.domain.bootstrap import confirm_agreement
from khufu.domain.plans import freeze
from khufu.domain.submission import Mode, Request
from tests.ledger_refusal import remove_mode_extensions
from tests.test_bootstrap import _ORIGIN, _SAMPLE
from tests.test_creation_readiness import _complete, _start
from tests.test_environment_create import _request
from tests.test_plan_digest import witness


@given(st.from_regex(r"[a-z][a-z0-9]{0,48}", fullmatch=True))
def test_restore_name(name: str) -> None:
    """Two names can legitimately have the same encoded body."""
    original = _request()
    recovered = restore_creation(name.encode(), original.encoding)
    assert recovered.environment_id == name, "Original name leaked into replay"
    assert recovered.encoding == original.encoding, "Fingerprint inputs changed"


@pytest.mark.parametrize("name", [b"", b"x" * 50, b"a\0b", b"\xff", b"-invalid"])
def test_invalid_name(name: bytes) -> None:
    """A valid body cannot rescue an inadmissible name."""
    with pytest.raises(environment.InvalidEnvironmentError):
        restore_creation(name, _request().encoding)


def test_invalid_bytes() -> None:
    """Fail closed even on semantically equivalent or deeply nested inputs."""
    raw = _request().encoding
    for data in (
        b"",
        b" " + raw,
        raw.replace(b'"version":1', b'"version":2'),
        b'{"version":1,' + raw[1:],
        raw[::-1],
        b"[" * 16384,
        b"x" * 16385,
    ):
        with pytest.raises(ValueError, match="creation body"):
            restore_creation(b"preview", data)


def test_foreign_keys(tmp_path: Path) -> None:
    """Exercise exact parent keys with real request, identity and inventory."""
    creation = _request()
    submitted = request(creation, m.Digest.of(b"key"))
    env = submitted.plan.environment
    job = m.Digest.of(b"job")
    body = identity_codec.encode(confirm_agreement(creation, _ORIGIN, _SAMPLE, _SAMPLE))
    resource = m.Digest.of(body)
    with ledger(tmp_path) as store:
        append(store, m.Environment(env), submitted.plan)
        with store.transaction():
            store.reserve_submission(submitted, job, Mode.SUPERVISED)
    with closing(sqlite3.connect(tmp_path / "ledger.db")) as db, db:
        db.execute("PRAGMA foreign_keys=ON")
        db.execute(
            "INSERT INTO creation_requests VALUES (?,?,?,?,?,?)",
            (
                job.value,
                env.value,
                submitted.plan.plan.value,
                submitted.key.value,
                creation.environment_id.encode(),
                creation.encoding,
            ),
        )
        ready = "INSERT INTO readiness VALUES (?,?,?,?)"
        row = (env.value, job.value, resource.value, body)
        with pytest.raises(sqlite3.IntegrityError, match="FOREIGN KEY"):
            db.execute(ready, row)
        db.execute("INSERT INTO inventories VALUES (?,?)", (resource.value, env.value))
        db.execute(ready, row)
        assert not db.execute("PRAGMA foreign_key_check").fetchall(), "Orphaned rows"
        _check_bounds(db)


def _check_bounds(db: sqlite3.Connection) -> None:
    """Exercise the SQLite bounds independently of domain validation."""
    for update, limit in (
        ("UPDATE creation_requests SET name=zeroblob(?)", 49),
        ("UPDATE creation_requests SET body=zeroblob(?)", 16_384),
        ("UPDATE readiness SET identity=zeroblob(?)", 16_384),
    ):
        assert db.execute(update, (limit,)).rowcount == 1, "Boundary was not reached"
        for size in (0, limit + 1):
            with pytest.raises(sqlite3.IntegrityError, match="CHECK constraint"):
                db.execute(update, (size,))


def test_v8_upgrade(tmp_path: Path) -> None:
    """Keep distinct scoped plans and modes through migration and reopening."""
    body = freeze(witness())
    jobs = []
    with ledger(tmp_path) as store, store.transaction():
        for label in (b"one", b"two"):
            env = m.Digest.of(label)
            plan = m.Plan(body.digest, env)
            store.insert(m.Environment(env))
            store.save_plan(plan, body)
            key = m.Digest.of(b"key")
            submission = Request(plan, ("run", "create"), key)
            job = store.reserve_submission(
                submission, m.Digest.of(b"job" + label), Mode.SUPERVISED
            )
            assert job is not None, "Missing fixture job"
            jobs.append((job.job, plan))
    with closing(sqlite3.connect(tmp_path / "ledger.db")) as db:
        remove_mode_extensions(db, keep_modes=True, keep_plans=True)
        db.execute("PRAGMA user_version=8")
        with (
            pytest.raises(m.LedgerError, match=r"^unsupported ledger settings$"),
            read_ledger(tmp_path),
        ):
            pass
        assert db.execute("PRAGMA user_version").fetchone() == (8,), "Reader migrated"
    with ledger(tmp_path) as upgraded:
        assert len(upgraded.job_ids()) == len(jobs), "Lost scoped jobs"
    with read_ledger(tmp_path) as reader:
        for identity, plan in jobs:
            assert reader.execution_mode(identity) is Mode.SUPERVISED, "Lost mode"
            assert reader.plan_body(plan) == body.encoding, "Changed application plan"
    with closing(sqlite3.connect(tmp_path / "ledger.db")) as db:
        assert db.execute("PRAGMA user_version").fetchone() == (11,), "Wrong version"
        assert not db.execute("SELECT * FROM creation_requests").fetchall(), "Backfill"


@scenario(
    str(Path(__file__).parent / "features/creation_readiness.feature"),
    "Cancellation does not transfer between matching creation plans",
)
def test_scoped_completion() -> None:
    """Use one real writer and two independent job scopes."""


@bdd_given(
    "two running creations with matching plans and caller keys", target_fixture="pair"
)
def _pair(tmp_path: Path) -> tuple[creation.Work, creation.Work]:
    """Admit both targets through the same ledger.

    Returns
    -------
    tuple
        The two independent claims.
    """
    with ledger(tmp_path) as store:
        return _start(store), _start(store, "sibling")


@when("one creation is cancelled before completion")
def _cancel(tmp_path: Path, pair: tuple[creation.Work, creation.Work]) -> None:
    """Complete only the surviving worker."""
    first, other = pair
    with ledger(tmp_path) as store, store.transaction():
        store.request_cancel(other.owner.attempt.job)
    with pytest.raises(jobs.TransitionError):
        _complete(tmp_path, other)
    _complete(tmp_path, first)


@then("only its peer retains readiness and inventory")
def _check_pair(tmp_path: Path, pair: tuple[creation.Work, creation.Work]) -> None:
    """Verify ownership after reopening the shared ledger."""
    with ledger(tmp_path) as store:
        for index, work in enumerate(pair):
            env = creation.request(work.creation, work.key).plan.environment
            assert len(store.owned(m.Inventory, env)) == 1 - index, "Crossed inventory"
        assert (
            readiness.read(store, pair[0].owner.attempt.job).request == pair[0].creation
        ), "Lost owner"
        with pytest.raises(m.LedgerReferenceError):
            readiness.read(store, pair[1].owner.attempt.job)
