"""Reopen real ledgers across the image build uncertainty boundaries."""

import dataclasses as dc
import sqlite3
import typing as typ
from contextlib import closing
from unittest import mock

import pytest

from khufu.adapters import frozen
from khufu.adapters.image_declaration import argument_digest
from khufu.adapters.image_records import ImageRecords
from khufu.adapters.ledger import ledger, read_ledger
from khufu.adapters.mutation_lock import EnvironmentLocks
from khufu.application import jobs as job_service
from khufu.application.images import ImageWorker, execute
from khufu.domain import jobs
from khufu.domain.image_receipts import ImageReceipt, Phase
from khufu.domain.images import BuildFailedError, Inputs
from khufu.domain.ledger import Digest, LedgerError
from khufu.ports.mutation_lock import LockBusyError
from tests import job_fixture as graph
from tests.image_fixture import OWNER, observe_reopen, run_build, start_worker
from tests.ledger_refusal import remove_mode_extensions, require_refusal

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
    arguments = (("TARGET", "preview"), ("BUILD_ID", _CANARY))
    settings = Inputs("linux/amd64", "Dockerfile", arguments)
    return frozen.freeze(source, tmp_path, settings)


@pytest.mark.parametrize("identity", [_ID, None])
def test_reopen(tmp_path: Path, staged: frozen.Frozen, identity: str | None) -> None:
    """Recover immutable provenance without rebuilding or consulting a tag."""
    plan = staged.plan
    directory = tmp_path / "db"
    with (
        ledger(directory) as store,
        mock.patch.object(
            frozen.Frozen,
            "build",
            return_value=identity,
            side_effect=None if identity else BuildFailedError(125),
        ),
    ):
        built = run_build(store, tmp_path / "db", staged)
        assert built == identity, "Wrong return value"
    with observe_reopen(directory), read_ledger(directory) as reader:
        attempt = job_service.recover(reader, graph.JOB).latest(graph.STEP)
        assert attempt, "Missing image attempt"
        receipt = reader.image_receipt(graph.JOB, graph.STEP, attempt.intent.attempt)
        assert receipt, "Missing receipt"
        assert receipt.identity == identity, "Lost image ID"
        assert receipt.exit_code == (None if identity else 125), "Wrong exit"
        assert receipt.name == plan.name, "Lost qualified image name"
        assert receipt.fingerprint == plan.fingerprint, "Lost input fingerprint"
        assert receipt.nonce == staged.stage.parent.name, "Wrong reservation"
        assert receipt.platform == "linux/amd64", "Wrong platform"
        assert receipt.recipe == "Dockerfile", "Wrong recipe"
        expected_args = Digest(
            f'[["BUILD_ID","{_CANARY}"],["TARGET","preview"]]'.encode()
        )
        assert receipt.arguments == expected_args, "Wrong parameter digest"
        assert receipt.arguments == argument_digest(plan.parameters), (
            "Reviewed arguments lost"
        )
        reordered = dc.replace(
            plan.parameters, arguments=tuple(sorted(plan.parameters.arguments))
        )
        assert receipt.arguments == argument_digest(reordered), (
            "Rejected reordered public options"
        )
        changed = dc.replace(
            plan.parameters,
            arguments=(("TARGET", "preview"), ("BUILD_ID", "different")),
        )
        assert receipt.arguments != argument_digest(changed), (
            "Substituted arguments accepted"
        )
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
            mock.patch.object(
                frozen.Frozen,
                "build",
                return_value=result,
                side_effect=None if result else BuildFailedError(1),
            ) as build,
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
        ("UPDATE image_receipts SET arguments=zeroblob(31)", "invalid ledger identity"),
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
        # Simulate damaged storage beyond the SQLite CHECK constraints.
        db.execute("PRAGMA ignore_check_constraints=ON")
        db.execute(statement)
    with (
        ledger(directory) as reader,
        pytest.raises(LedgerError, match=reason),
    ):
        reader.image_receipt(graph.JOB, graph.STEP, staged.plan.attempt)


def test_upgrade_v5(tmp_path: Path, staged: frozen.Frozen) -> None:
    """Preserve cancellation and worker identity through rollback and upgrade."""
    directory = tmp_path / "db"
    path = directory / "ledger.db"
    with ledger(directory) as store, store.transaction():
        store.request_cancel(graph.JOB)
    with closing(sqlite3.connect(path)) as db, db:
        remove_mode_extensions(db)
        db.execute("DROP TABLE image_receipts")
        db.execute("PRAGMA user_version=5")
    require_refusal(directory, "unsupported ledger settings", read_only=True)
    with mock.patch("khufu.adapters.ledger_schema.IMAGES", "invalid DDL"):
        require_refusal(directory, "^ledger migration v11 transaction failed$")
    with closing(sqlite3.connect(path)) as db:
        assert db.execute("PRAGMA user_version").fetchone() == (5,), "Version leaked"
        columns = db.execute("PRAGMA table_info(image_receipts)").fetchall()
        assert not columns, "Partial upgrade"
        assert not db.execute("PRAGMA foreign_key_check").fetchall(), "Broken links"
    with ledger(directory) as upgraded:
        assert upgraded.worker(graph.JOB) == OWNER, "Worker lost"
        assert upgraded.cancelling(graph.JOB), "Cancellation lost"
        with (
            mock.patch.object(frozen.Frozen, "build", return_value=_ID) as build,
            pytest.raises(jobs.TransitionError),
        ):
            run_build(upgraded, directory, staged)
        build.assert_not_called()
        assert not job_service.recover(upgraded, graph.JOB).attempts, "Intent leaked"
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


@pytest.fixture
def dispatching(staged: frozen.Frozen) -> ImageReceipt:
    """Reach the sole phase that admits terminal observations.

    Returns
    -------
    ImageReceipt
        A pending receipt with the staged declaration intact.
    """
    return ImageReceipt.reserve(staged.plan).advance(Phase.DISPATCHING)


@pytest.mark.parametrize("exit_code", [1, 255])
def test_terminal_evidence(dispatching: ImageReceipt, exit_code: int) -> None:
    """Accept status endpoints and keep failure data off verified successes."""
    failed = dispatching.advance(Phase.FAILED, exit_code=exit_code)
    success = dispatching.advance(Phase.SUCCEEDED, identity=_ID)
    assert failed.exit_code == exit_code, "Lost process exit"
    assert success.identity == _ID, "Lost verified image"
    with pytest.raises(LedgerError, match="invalid image receipt"):
        dc.replace(success, exit_code=exit_code)
    with pytest.raises(LedgerError, match="invalid image receipt"):
        dc.replace(failed, identity=_ID)


@pytest.mark.parametrize("status", [-1, 0, 256, True])
def test_invalid_status(dispatching: ImageReceipt, status: int) -> None:
    """A failed receipt can carry only an ordinary non-zero process status."""
    with pytest.raises(LedgerError, match="invalid image receipt"):
        dispatching.advance(Phase.FAILED, exit_code=status)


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
        run = job_service.recover(store, graph.JOB)
        assert not run.attempts, "Reserved while stale"
        assert store.worker(graph.JOB) == OWNER, "Stale worker replaced claimant"


def test_terminal_prune(tmp_path: Path, staged: frozen.Frozen) -> None:
    """Prune the receipt only after the step and owning worker have finished."""
    from khufu.application.lifecycle import prune
    from khufu.application.supervision import finalize
    from khufu.domain.supervision import Stop

    directory = tmp_path / "db"
    key = graph.JOB, graph.STEP, staged.plan.attempt
    with (
        ledger(directory) as store,
        mock.patch.object(frozen.Frozen, "build", return_value=_ID),
    ):
        assert run_build(store, directory, staged) == _ID, "No verified result"
        job_service.advance(store, graph.JOB, jobs.State.SUCCEEDED)
        assert not prune(store, graph.JOB), "Pruned while worker active"
        assert store.image_receipt(*key), "Lost active receipt"
        stop = Stop("success", "0", "b" * 32)
        assert finalize(store, OWNER.attempt, "a" * 32, stop), "Worker not finalized"
        assert prune(store, graph.JOB), "Terminal job retained"
    with ledger(directory) as reader:
        assert reader.control(graph.JOB) == "pruned", "Lost tombstone"
        assert reader.image_receipt(*key) is None, "Orphan receipt"
