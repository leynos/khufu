"""Reopen real ledgers across the image build uncertainty boundaries."""

import dataclasses as dc
import sqlite3
import typing as typ
from contextlib import closing
from unittest import mock

import pytest

from khufu.adapters import frozen
from khufu.adapters.image_records import ImageRecords
from khufu.adapters.ledger import ledger
from khufu.adapters.mutation_lock import EnvironmentLocks
from khufu.application import jobs as job_service
from khufu.application.images import ImageWorker, execute
from khufu.domain import jobs
from khufu.domain.image_receipts import ImageReceipt, Phase
from khufu.domain.images import BuildFailedError, Inputs
from khufu.domain.ledger import Digest, LedgerError
from khufu.ports.mutation_lock import LockBusyError
from tests import job_fixture as graph
from tests.image_fixture import OWNER, run_build, start_worker

if typ.TYPE_CHECKING:
    from pathlib import Path

_ID = "sha256:" + "a" * 64
_CANARY = "must-never-enter-the-database"


@pytest.fixture
def staged(tmp_path: Path) -> frozen.Frozen:
    """Reserve a real private context with one argument.

    Returns
    -------
    frozen.Frozen
        A verified build and registered job in sibling storage.
    """
    source = tmp_path / "source"
    source.mkdir()
    (source / "Dockerfile").write_bytes(b"FROM scratch\n")
    with ledger(tmp_path / "db") as store:
        start_worker(store)
    return frozen.freeze(
        source,
        tmp_path,
        Inputs(
            "linux/amd64", "Dockerfile", (("TARGET", "preview"), ("BUILD_ID", _CANARY))
        ),
    )


@pytest.mark.parametrize("identity", [_ID, None])
def test_reopen(tmp_path: Path, staged: frozen.Frozen, identity: str | None) -> None:
    """Recover immutable provenance without rebuilding or consulting a tag."""
    plan = staged.plan
    directory = tmp_path / "db"
    with (
        ledger(directory) as store,
        mock.patch.object(frozen.Frozen, "build", return_value=identity),
    ):
        built = run_build(store, tmp_path / "db", staged)
        assert built == identity, "Wrong return value"
    with ledger(directory) as reader:
        attempt = job_service.recover(reader, graph.JOB).latest(graph.STEP)
        assert attempt, "Missing image attempt"
        receipt = reader.image_receipt(graph.JOB, graph.STEP, attempt.intent.attempt)
        assert receipt, "Missing receipt"
        assert receipt.identity == identity, "Lost image ID"
        assert receipt.exit_code is None, "Invented a process status"
        assert receipt.name == plan.name, "Lost qualified image name"
        assert receipt.fingerprint == plan.fingerprint, "Lost input fingerprint"
        assert receipt.nonce == staged.stage.parent.name, "Wrong reservation"
        assert receipt.platform == "linux/amd64", "Wrong platform"
        assert receipt.recipe == "Dockerfile", "Wrong recipe"
        expected_args = Digest(
            f'[["BUILD_ID","{_CANARY}"],["TARGET","preview"]]'.encode()
        )
        assert receipt.arguments == expected_args, "Wrong parameter digest"
        assert receipt.matches_arguments(plan.parameters), "Reviewed arguments lost"
        reordered = dc.replace(
            plan.parameters, arguments=tuple(sorted(plan.parameters.arguments))
        )
        assert receipt.matches_arguments(reordered), "Rejected reordered public options"
        changed = dc.replace(
            plan.parameters,
            arguments=(("TARGET", "preview"), ("BUILD_ID", "different")),
        )
        assert not receipt.matches_arguments(changed), "Substituted arguments accepted"
        expected = "succeeded" if identity else "failed"
        assert receipt.phase.value == expected, "Wrong terminal phase"
        foreign = reader.image_receipt(graph.JOB, graph.STEP, Digest(b"other"))
        assert foreign is None, "Wrong attempt"
        for path in directory.iterdir():
            assert _CANARY.encode() not in path.read_bytes(), "Leaked argument"


@pytest.mark.parametrize("cut", list(Phase))
def test_interrupted_write(tmp_path: Path, staged: frozen.Frozen, cut: Phase) -> None:
    """Failure after a receipt write must roll back the paired history row."""
    directory = tmp_path / "db"
    expected = {
        Phase.RESERVED: None,
        Phase.DISPATCHING: Phase.RESERVED,
        Phase.SUCCEEDED: Phase.DISPATCHING,
        Phase.FAILED: Phase.DISPATCHING,
    }[cut]
    result = None if cut is Phase.FAILED else _ID
    with ledger(directory) as store:
        save = store.save_image

        def crash(job: Digest, step: Digest, receipt: ImageReceipt) -> None:
            """Interrupt one transaction after both writes.

            Raises
            ------
            InterruptedError
                When the selected boundary is reached.
            """
            save(job, step, receipt)
            if receipt.phase is cut:
                raise InterruptedError

        with (
            mock.patch.object(store, "save_image", side_effect=crash),
            mock.patch.object(frozen.Frozen, "build", return_value=result) as build,
            pytest.raises(InterruptedError),
        ):
            run_build(store, tmp_path / "db", staged)
        assert build.called == (expected is Phase.DISPATCHING), "Unsafe dispatch"
    with ledger(directory) as reopened:
        current = reopened.image_receipt(graph.JOB, graph.STEP, staged.plan.attempt)
        phase = current.phase if current else None
        assert phase is expected, "Wrong durable boundary"
        attempt = job_service.recover(reopened, graph.JOB).latest(graph.STEP)
        if expected is None:
            assert attempt is None, "Orphaned intent"
        else:
            assert attempt, "Missing declaration"
            assert attempt.outcome is None, "Uncommitted image outcome"
            with (
                mock.patch.object(frozen.Frozen, "build") as build,
                pytest.raises(jobs.TransitionError),
            ):
                run_build(reopened, directory, staged)
            build.assert_not_called()


def test_interrupted_command(tmp_path: Path, staged: frozen.Frozen) -> None:
    """A competing reader sees a reservation before command completion."""
    directory = tmp_path / "db"

    def interrupt() -> None:
        """Observe from an independent connection during execution.

        Raises
        ------
        InterruptedError
            Simulate losing the command response.
        """
        competing = EnvironmentLocks(directory)
        with pytest.raises(LockBusyError), competing.hold(Digest.of(b"environment"), 0):
            pass
        with ledger(directory) as reader:
            current = reader.image_receipt(graph.JOB, graph.STEP, staged.plan.attempt)
            assert current, "Missing committed reservation"
            assert current.phase is Phase.DISPATCHING, "Misclassified activity"
        raise InterruptedError

    with (
        ledger(directory) as store,
        mock.patch.object(frozen.Frozen, "build", side_effect=interrupt),
        pytest.raises(InterruptedError),
    ):
        run_build(store, tmp_path / "db", staged)
    with ledger(directory) as reopened:
        receipt = reopened.image_receipt(graph.JOB, graph.STEP, staged.plan.attempt)
        assert receipt, "Lost interrupted attempt"
        assert receipt.identity is None, "Inferred success"
        assert receipt.phase is Phase.DISPATCHING, "Lost uncertainty"


def test_reject_unowned_receipt(tmp_path: Path, staged: frozen.Frozen) -> None:
    """Only matching build history can justify a persisted reservation."""
    reserved = ImageReceipt.reserve(staged.plan)
    with ledger(tmp_path / "db") as store:
        with pytest.raises(LedgerError, match="transaction required"):
            ImageRecords.save_image(store, graph.JOB, graph.STEP, reserved)
        with pytest.raises(LedgerError, match="matching history"), store.transaction():
            store.save_image(graph.JOB, graph.STEP, reserved)
        with pytest.raises(LedgerError, match="invalid image receipt"):
            dc.replace(reserved, identity=_ID)
        with pytest.raises(LedgerError, match="invalid image receipt"):
            dc.replace(reserved, phase=Phase.SUCCEEDED, identity="short")


@pytest.mark.parametrize(
    ("statement", "reason"),
    [
        (
            "UPDATE image_receipts SET identity='sha256:'||lower(hex(zeroblob(32)))",
            "matching history",
        ),
        ("UPDATE image_receipts SET recipe='../Dockerfile'", "invalid stored image"),
        (
            (
                "UPDATE image_receipts SET nonce=lower(hex(zeroblob(16))),"
                "name='localhost/khufu/build:'||lower(hex(zeroblob(16)))"
            ),
            "invalid stored image",
        ),
        (
            "UPDATE image_receipts SET phase='dispatching',identity=NULL",
            "matching history",
        ),
    ],
)
def test_evidence_tamper(
    tmp_path: Path, staged: frozen.Frozen, statement: str, reason: str
) -> None:
    """Refuse a substituted result, reservation, recipe or downgraded phase."""
    directory = tmp_path / "db"
    with (
        ledger(directory) as store,
        mock.patch.object(frozen.Frozen, "build", return_value=_ID),
    ):
        built = run_build(store, tmp_path / "db", staged)
        assert built == _ID, "Failed before the tamper control"
        receipt = store.image_receipt(graph.JOB, graph.STEP, staged.plan.attempt)
        assert receipt, "Missing outcome"
        with pytest.raises(LedgerError, match="conflicting"), store.transaction():
            store.save_image(graph.JOB, graph.STEP, receipt)
    with closing(sqlite3.connect(directory / "ledger.db")) as db, db:
        db.execute(statement)
    with (
        ledger(directory) as reader,
        pytest.raises(LedgerError, match=reason),
    ):
        reader.image_receipt(graph.JOB, graph.STEP, staged.plan.attempt)


def test_upgrade_v4(tmp_path: Path) -> None:
    """Migration retains the job and never guesses legacy image ownership."""
    with ledger(tmp_path) as store:
        graph.enqueue(store)
    with closing(sqlite3.connect(tmp_path / "ledger.db")) as db, db:
        db.execute("DROP TABLE image_receipts")
        db.execute("PRAGMA user_version=4")
    with ledger(tmp_path) as upgraded:
        assert upgraded.steps(graph.JOB)[0].step == graph.STEP, "Step lost"
        legacy = upgraded.image_receipt(graph.JOB, graph.STEP, Digest(b"legacy"))
        assert legacy is None, "Invented receipt"


def test_command_failure(tmp_path: Path, staged: frozen.Frozen) -> None:
    """A nonzero local command status survives independently of stderr."""
    with (
        ledger(tmp_path / "db") as store,
        mock.patch.object(frozen.Frozen, "build", side_effect=BuildFailedError(125)),
    ):
        result = run_build(store, tmp_path / "db", staged)
        assert result is None, "Failure returned an ID"
        attempt = job_service.recover(store, graph.JOB).latest(graph.STEP)
        assert attempt, "Missing failed attempt"
        assert attempt.outcome, "Failure had no recorded observation"
        assert attempt.outcome.result is jobs.Result.FAILURE, "Incorrect outcome"
    with ledger(tmp_path / "db") as reader:
        receipt = reader.image_receipt(graph.JOB, graph.STEP, staged.plan.attempt)
        assert receipt, "Missing receipt"
        assert receipt.phase is Phase.FAILED, "Lost failed state"
        assert receipt.exit_code == 125, "Lost Podman exit"
        for code in (True, -1, 0, 256):
            with pytest.raises(LedgerError, match="invalid image receipt"):
                dc.replace(receipt, exit_code=code)


@pytest.mark.parametrize("exit_code", [1, 255])
def test_terminal_evidence(staged: frozen.Frozen, exit_code: int) -> None:
    """Accept status endpoints and keep failure data off verified successes."""
    reserved = ImageReceipt.reserve(staged.plan)
    failed = dc.replace(reserved, phase=Phase.FAILED, exit_code=exit_code)
    success = dc.replace(reserved, phase=Phase.SUCCEEDED, identity=_ID)
    assert ImageReceipt._valid_exit_code(failed), "Rejected a valid process exit"
    assert ImageReceipt._valid_identity(success), "Rejected a verified image"
    with pytest.raises(LedgerError, match="invalid image receipt"):
        dc.replace(success, exit_code=exit_code)
    with pytest.raises(LedgerError, match="invalid image receipt"):
        dc.replace(failed, identity=_ID)


@pytest.mark.parametrize("status", [-1, 0, 256, True])
def test_invalid_status(staged: frozen.Frozen, status: int) -> None:
    """A failed receipt can carry only an ordinary non-zero process status."""
    reserved = ImageReceipt.reserve(staged.plan)
    with pytest.raises(LedgerError, match="invalid image receipt"):
        dc.replace(reserved, phase=Phase.FAILED, exit_code=status)


def test_locked_build(tmp_path: Path, staged: frozen.Frozen) -> None:
    """A competing mutation prevents intent and command dispatch."""
    directory = tmp_path / "db"
    with (
        ledger(directory) as store,
        EnvironmentLocks(directory).hold(Digest.of(b"environment"), 0),
        mock.patch.object(frozen.Frozen, "build", return_value=_ID) as build,
    ):
        with pytest.raises(LockBusyError):
            run_build(store, tmp_path / "db", staged)
        build.assert_not_called()
        assert not job_service.recover(store, graph.JOB).attempts, "Reserved while busy"


def test_stale_worker(tmp_path: Path, staged: frozen.Frozen) -> None:
    """A different invocation may neither reserve nor start a build."""
    directory = tmp_path / "db"
    stale = dc.replace(OWNER, invocation="b" * 32)
    worker = ImageWorker(stale, EnvironmentLocks(directory), timeout=0)
    with (
        ledger(directory) as store,
        mock.patch.object(frozen.Frozen, "build", return_value=_ID) as build,
    ):
        with pytest.raises(jobs.TransitionError):
            execute(store, worker, graph.STEP, staged)
        build.assert_not_called()
        assert not job_service.recover(store, graph.JOB).attempts, (
            "Reserved while stale"
        )
