"""Verify private image diagnostics without promoting them to durable evidence."""

import asyncio
import json
import secrets
import typing as typ
from unittest import mock

import cuprum
import pytest

from khufu.adapters.frozen import freeze
from khufu.adapters.ledger import ledger
from khufu.adapters.mutation_lock import EnvironmentLocks
from khufu.adapters.supervised_stage import supervise
from khufu.application.image_diagnostics import stage_refusal
from khufu.application.images import ImageWorker, execute
from khufu.application.job_controls import Observers
from khufu.application.jobs import advance, recover
from khufu.application.lifecycle import resume
from khufu.domain.image_receipts import Phase
from khufu.domain.images import Inputs, StaleBuildError
from khufu.domain.jobs import State
from khufu.domain.ledger import Digest, Job
from khufu.ports.mutation_lock import LockBusyError
from tests.image_fixture import OWNER, start_worker
from tests.job_fixture import JOB, STEP
from tests.service_fixture import ABSENT_SERVICE

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from pathlib import Path


@pytest.mark.parametrize(
    ("reason", "phase"),
    [
        ("PREFLIGHT_DRIFT", "preflight"),
        ("COMMAND_DRIFT", "dispatching"),
        ("BUILD_EXIT", "failed"),
        ("IDENTITY_UNAVAILABLE", "inspection"),
        ("IDENTITY_MISMATCH", "inspection"),
    ],
)
@pytest.mark.parametrize("sink_mode", ["reject", "raise"])
def test_build_signal(tmp_path: Path, reason: str, phase: str, sink_mode: str) -> None:
    """A refusing sink cannot turn uncertainty into success or hide an exit."""
    canary = secrets.token_hex(16)
    root = tmp_path / canary
    root.mkdir()
    recipe = root / "Dockerfile"
    recipe.write_bytes(b"FROM scratch")
    stage = freeze(
        root, tmp_path, Inputs("linux/amd64", "Dockerfile", (("TARGET", canary),))
    )
    directory = tmp_path / "ledger"
    sink, events = _record(directory, canary, sink_mode)

    def command(*, capture: bool = True) -> mock.Mock:
        """Drive the production build and inspection adapters.

        Returns
        -------
        mock.Mock
            A controlled process result with private error text.
        """
        if capture:
            return mock.Mock(
                stdout="b" * 64,
                stderr=canary,
                exit_code=int(reason == "IDENTITY_UNAVAILABLE"),
            )
        if reason == "COMMAND_DRIFT":
            recipe.write_text(canary)
        (stage.stage.parent / "iid").write_bytes(b"a" * 64)
        return mock.Mock(exit_code=125 if reason == "BUILD_EXIT" else 0, stderr=canary)

    worker = ImageWorker(OWNER, EnvironmentLocks(directory), 0, sink=sink)
    with (
        ledger(directory) as store,
        mock.patch.object(cuprum.SafeCmd, "run_sync", side_effect=command) as run,
    ):
        start_worker(store)
        if reason == "PREFLIGHT_DRIFT":
            recipe.write_text(canary)
        if reason == "BUILD_EXIT":
            assert execute(store, worker, STEP, stage) is None, "Definite failure lost"
        else:
            error = StaleBuildError if reason.endswith("DRIFT") else RuntimeError
            with pytest.raises(error):
                execute(store, worker, STEP, stage)
        assert (
            run.call_count
            == {"preflight": 0, "dispatching": 1, "failed": 1, "inspection": 2}[phase]
        ), "Wrong dispatch"
    _check_event(events, sink, reason, phase)
    _check_saved(directory, stage.plan.attempt, phase, (sink, events))


def _record(
    directory: Path, canary: str, sink_mode: str
) -> tuple[mock.Mock, list[str]]:
    """Record offers outside the writer.

    Returns
    -------
    tuple[mock.Mock,list[str]]
        The rejecting sink and its received messages.
    """
    events: list[str] = []

    def emit(message: str) -> bool:
        """Reacquire an independent writer before acknowledging observation.

        Returns
        -------
        bool
            Always reject the offered record.

        Raises
        ------
        OSError
            Simulate a broken private stream.
        """
        with ledger(directory) as peer, peer.transaction():
            events.append(message)
        if sink_mode == "raise":
            raise OSError(canary)
        return False

    return mock.Mock(emit=mock.Mock(side_effect=emit)), events


def _check_event(events: list[str], sink: mock.Mock, reason: str, phase: str) -> None:
    """Check all allowed fields."""
    fields: dict[str, object] = {
        "operation": "build",
        "reason": reason,
        "phase": phase,
        "attempt": OWNER.attempt.number,
    }
    if phase == "failed":
        fields["exit_code"] = 125
    sink.emit.assert_called_once()
    assert list(map(json.loads, events)) == [{"message": "image", "fields": fields}], (
        "Unsafe event"
    )


def _check_saved(
    directory: Path, attempt: Digest, phase: str, recording: tuple[mock.Mock, list[str]]
) -> None:
    """Reopen the durable record before trying recovery."""
    sink, events = recording
    with ledger(directory) as reader:
        run_state = recover(reader, JOB)
        if phase == "preflight":
            assert not run_state.attempts, "Reserved stale input"
            return
        saved = reader.image_receipt(JOB, STEP, attempt)
        assert saved, "Missing receipt"
        expected = Phase.FAILED if phase == "failed" else Phase.DISPATCHING
        assert saved.phase is expected, "Changed durable evidence"
        if phase != "failed":
            assert run_state.attempts[-1].outcome is None, "Manufactured outcome"
            advance(reader, JOB, State.INTERRUPTED)
            job = reader.lookup(Job, JOB)
            assert job is not None, "Missing job"
            checks = Observers(inspect=lambda _: ABSENT_SERVICE, sink=sink)
            assert resume(reader, job, observers=checks) is State.INDETERMINATE, (
                "Unproved recovery"
            )
            assert len(events) == 2, "Unresolved image not reported once"
            assert json.loads(events[-1])["fields"] == {
                "operation": "recover",
                "reason": "UNRESOLVED",
                "phase": "indeterminate",
                "attempt": OWNER.attempt.number,
            }, "Wrong recovery event"


def test_stage_signal(tmp_path: Path) -> None:
    """Missing input refuses the child without exposing its private workspace."""
    sink = mock.Mock()
    source = tmp_path / secrets.token_hex(12)
    source.mkdir()

    async def missing() -> None:
        """Drive the installed staging boundary before the first copy."""
        with pytest.raises(ValueError, match="acknowledgement"):
            async with supervise(
                source,
                tmp_path,
                Inputs("linux/amd64", "Dockerfile"),
                on_refusal=stage_refusal(sink),
            ):
                pytest.fail("Missing recipe accepted")

    asyncio.run(missing())
    sink.emit.assert_called_once()
    assert json.loads(sink.emit.call_args.args[0])["fields"] == {
        "operation": "stage",
        "phase": "staging",
        "reason": "STAGE_REFUSED",
    }, "Unsafe staging event"


@pytest.fixture(autouse=True)
def _no_public_output(capfd: pytest.CaptureFixture[str]) -> cabc.Iterator[None]:
    """Require private signals to stay off both public channels.

    Yields
    ------
    None
        One monitored image operation.
    """
    yield
    assert capfd.readouterr() == ("", ""), "Private diagnostic escaped"


@pytest.mark.parametrize("has_sink", [True, False])
@pytest.mark.parametrize("missing", [True, False])
def test_unreadable_identity(tmp_path: Path, *, has_sink: bool, missing: bool) -> None:
    """Preserve file errors and never complete an unverifiable image intent."""
    source = tmp_path / "source"
    source.mkdir()
    (source / "Dockerfile").write_bytes(b"FROM scratch")
    stage = freeze(source, tmp_path, Inputs("linux/amd64", "Dockerfile"))
    directory = tmp_path / "ledger"
    sink = mock.Mock()
    worker = ImageWorker(
        OWNER, EnvironmentLocks(directory), 0, sink=sink if has_sink else None
    )

    def built(*, capture: bool) -> mock.Mock:
        """Simulate success with an unreadable ID.

        Returns
        -------
        mock.Mock
            A successful process result.
        """
        assert not capture, "Inspection ran without a usable ID"
        if not missing:
            (stage.stage.parent / "iid").write_bytes(b"\xff")
        return mock.Mock(exit_code=0, stderr="")

    with (
        ledger(directory) as store,
        mock.patch.object(cuprum.SafeCmd, "run_sync", side_effect=built) as run,
    ):
        start_worker(store)
        with pytest.raises(FileNotFoundError if missing else UnicodeDecodeError):
            execute(store, worker, STEP, stage)
        run.assert_called_once_with(capture=False)
    sink.emit.assert_not_called()
    with ledger(directory) as reader:
        saved = reader.image_receipt(JOB, STEP, stage.plan.attempt)
        assert saved is not None, "Missing receipt"
        assert saved.phase is Phase.DISPATCHING, "Discarded uncertain ID"
        assert recover(reader, JOB).attempts[-1].outcome is None, "Invented success"


@pytest.mark.parametrize("sink_mode", ["reject", "raise"])
def test_busy_signal(tmp_path: Path, sink_mode: str) -> None:
    """Preserve the original lock refusal before reservation or dispatch."""
    directory = tmp_path / "ledger"
    canary = secrets.token_hex(16)
    sink, events = _record(directory, canary, sink_mode)
    busy = LockBusyError(canary)
    locks = mock.MagicMock()
    locks.hold.return_value.__enter__.configure_mock(side_effect=busy)
    worker = ImageWorker(OWNER, locks, 0, sink=sink)
    stage = mock.Mock()
    with ledger(directory) as store:
        start_worker(store)
        with pytest.raises(LockBusyError) as caught:
            execute(store, worker, STEP, stage)
        assert caught.value is busy, "Changed contention outcome"
        stage.verify.assert_not_called()
        stage.build.assert_not_called()
        assert not recover(store, JOB).attempts, "Reserved while busy"
    _check_event(events, sink, "LOCK_BUSY", "locking")


@pytest.mark.parametrize("is_known", [True, False])
def test_preflight_exception(tmp_path: Path, *, is_known: bool) -> None:
    """Classify subclasses while preserving unrelated exceptions without a signal."""

    class SourceChangedError(StaleBuildError):
        """A specialized adapter rejection."""

    error = SourceChangedError() if is_known else ValueError()
    stage = mock.Mock()
    stage.verify.configure_mock(side_effect=error)
    directory = tmp_path / "ledger"
    sink, events = _record(directory, secrets.token_hex(16), "reject")
    worker = ImageWorker(OWNER, EnvironmentLocks(directory), 0, sink=sink)
    with ledger(directory) as store:
        start_worker(store)
        with pytest.raises(type(error)) as caught:
            execute(store, worker, STEP, stage)
        assert caught.value is error, "Changed exception"
        stage.build.assert_not_called()
    if is_known:
        _check_event(events, sink, "PREFLIGHT_DRIFT", "preflight")
    else:
        sink.emit.assert_not_called()
