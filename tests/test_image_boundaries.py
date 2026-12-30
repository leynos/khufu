"""Check frozen input selection, query purity and refusal at command handoff."""

import dataclasses as dc
import os
import shutil
from pathlib import Path
from tempfile import mkdtemp
from unittest import mock

import cuprum
import pytest
from cmd_mox import CmdMox
from hypothesis import given, settings
from hypothesis import strategies as st
from hypothesis.stateful import RuleBasedStateMachine, rule

from khufu.adapters import image_ignore, image_snapshot
from khufu.adapters.commands import images as commands
from khufu.adapters.frozen import Frozen, freeze
from khufu.adapters.ledger import ledger
from khufu.application.jobs import recover
from khufu.domain import images, jobs
from khufu.domain.images import Entry, Inputs, StaleBuildError, fingerprint
from tests.image_fixture import run_build, start_worker
from tests.job_fixture import JOB

PARAMS = Inputs("linux/amd64", "Dockerfile")


@given(st.binary(max_size=250), st.text(alphabet="ab/", min_size=1, max_size=30))
def test_framing(payload: bytes, name: str) -> None:
    """A byte moved across field boundaries cannot alias another record."""
    first = Entry(name, "file", 0o600, b"x" + payload)
    second = dc.replace(first, path=name + "x", payload=payload)
    expected = fingerprint(PARAMS, b"", [first])
    assert expected != fingerprint(PARAMS, b"", [second]), "Framing lost"
    assert expected != fingerprint(PARAMS, b"x", [first]), "Ignore rules omitted"


def test_duplicate_argument() -> None:
    """Reject duplicate names before a later value can shadow the first."""
    with pytest.raises(ValueError, match="Duplicate build argument"):
        images._arguments((("X", "one"), ("X", "two")))


@pytest.fixture
def reservation(tmp_path: Path) -> Frozen:
    """Prepare a fresh worker-owned source.

    Returns
    -------
    Frozen
        One handoff with an initially valid recipe.
    """
    source = tmp_path / "context"
    source.mkdir()
    (source / "Dockerfile").write_bytes(b"FROM scratch")
    return freeze(source, tmp_path, PARAMS)


@pytest.mark.parametrize(
    ("exception", "retained"),
    [
        ("!./cache/keep.txt", {"keep.txt"}),
        ("!cache/keep.txt", {"keep.txt"}),
        ("!cache/*.txt", {"keep.txt", "drop.txt"}),
        ("!cache/sub/keep", {"sub/keep"}),
        ("!**/keep.txt", set()),
        ("!cache/nonexistent", set()),
        ("!cache/keep.txt\ncache/keep.txt", set()),
        ("!cache/sub/keep\ncache/sub/", set()),
    ],
)
def test_descendant_exception(
    tmp_path: Path, reservation: Frozen, exception: str, retained: set[str]
) -> None:
    """Match rootless Buildah's literal descent and inherited exclusion."""
    source = reservation.source
    (source / "cache/sub").mkdir(parents=True)
    for name in ("keep.txt", "drop.txt", "sub/keep", "sub/other"):
        (source / "cache" / name).touch()
    (source / ".containerignore").write_bytes(f"cache/\n{exception}\n".encode())
    target = freeze(source, tmp_path, PARAMS).stage / "cache"
    actual = {str(p.relative_to(target)) for p in target.rglob("*") if p.is_file()}
    assert actual == retained, "Wrong re-included files"
    assert target.exists() == bool(retained), "Incorrect ancestor preservation"


def test_late_drift(tmp_path: Path, reservation: Frozen) -> None:
    """Mutate after preflight but before the concrete build guard."""
    verify = Frozen.verify

    def change_after_check(item: Frozen) -> None:
        """Expose the edit to the next verification."""
        verify(item)
        (item.source / "late").touch()

    with ledger(tmp_path / "state") as store, CmdMox() as mox:
        start_worker(store)
        seen = []
        mox.stub("podman").runs(lambda call: (seen.append(call) or "", "", 1))
        mox.replay()
        with (
            mock.patch.object(Frozen, "verify", change_after_check),
            pytest.raises(StaleBuildError),
        ):
            run_build(store, tmp_path / "state", reservation)
        assert not seen, "Podman invoked after drift"
        assert recover(store, JOB).attempts[0].outcome is None, "Claimed an outcome"


@pytest.mark.parametrize("restore", [False, True])
def test_changed_during_build(reservation: Frozen, *, restore: bool) -> None:
    """Refuse a stage changed during the command even if bytes are restored."""
    recipe = reservation.stage / "Dockerfile"
    original = recipe.read_bytes()

    def change() -> tuple[str, str, int]:
        """Simulate an interfering writer during the command.

        Returns
        -------
        tuple
            Command output and status.
        """
        recipe.write_bytes(b"changed")
        if restore:
            recipe.write_bytes(original)
        return "", "", 8

    with CmdMox() as mox:
        mox.mock("podman").runs(lambda _: change())
        mox.replay()
        with pytest.raises(StaleBuildError):
            reservation.build()


@pytest.mark.parametrize("status", [None, -9, 256])
def test_command_interruption(
    tmp_path: Path, reservation: Frozen, status: int | None
) -> None:
    """Neither interruption nor an invalid process status is a definite result."""
    if status is None:
        response = mock.Mock(side_effect=KeyboardInterrupt)
        expected = pytest.raises(KeyboardInterrupt)
    else:
        response = mock.Mock(return_value=mock.Mock(exit_code=status))
        expected = pytest.raises(ValueError, match="Unconfirmed build exit")
    with ledger(tmp_path / "state") as store:
        start_worker(store)
        with (
            mock.patch.object(cuprum.SafeCmd, "run_sync", response) as run,
            expected,
        ):
            run_build(store, tmp_path / "state", reservation)
        run.assert_called_once_with(capture=False)
        assert recover(store, JOB).attempts[0].outcome is None, "Claimed success"


@given(
    st.lists(
        st.sampled_from(["src", "src/main", "src/*", "src/**", "other"]).flatmap(
            lambda text: st.sampled_from([text, "!" + text])
        ),
        max_size=20,
    ),
    st.sampled_from(["main", "test", ".hidden"]),
)
def test_last_rule(lines: list[str], name: str) -> None:
    """Apply the last matching instruction, including inherited exclusions."""
    expected = True
    for line in lines:
        if line.removeprefix("!") in {"src", "src/*", "src/**", "src/" + name}:
            expected = line.startswith("!")
    rules = image_ignore.patterns("\n".join(lines).encode())
    assert image_ignore.include("src/" + name, rules) == expected, "Lost precedence"


def test_verify_read_only(reservation: Frozen) -> None:
    """Even a rewritten identical file would change its inode or change time."""
    roots = (reservation.source, reservation.stage)
    before = [file.stat() for root in roots for file in root.rglob("*")]
    with mock.patch.object(cuprum.SafeCmd, "run_sync") as run:
        reservation.verify()
    run.assert_not_called()
    after = [file.stat() for root in roots for file in root.rglob("*")]
    assert before == after, "Verification modified an input"


@pytest.mark.parametrize("linked", [True, False])
def test_bad_recipe(reservation: Frozen, *, linked: bool) -> None:
    """Keep recipe configuration errors distinct from ordinary drift."""
    recipe = reservation.source / "Dockerfile"
    recipe.unlink()
    if linked:
        recipe.symlink_to(reservation.stage / "Dockerfile")
    with pytest.raises(ValueError, match="Missing or linked build recipe") as caught:
        reservation.verify()
    assert not isinstance(caught.value, StaleBuildError), "Misclassified recipe"


class ReservationMachine(RuleBasedStateMachine):
    """Generate interleavings of verified reads, reservation reuse and drift."""

    def __init__(self) -> None:
        """Create an independent context for each history."""
        super().__init__()
        self.workspace = Path(mkdtemp(prefix="khufu-history-"))
        self.source = self.workspace / "source"
        self.source.mkdir()
        (self.source / "Dockerfile").write_bytes(b"FROM scratch")
        self.reserve()

    @rule()
    def reserve(self) -> None:
        """Begin a new attempt on the latest source."""
        self.item = freeze(self.source, self.workspace, PARAMS)
        self.stale = False
        self.used = False

    @rule(target_name=st.sampled_from(["source", "stage", "nonce", "iid"]))
    def disturb(self, target_name: str) -> None:
        """Change an input or consume the reservation."""
        if target_name == "iid":
            (self.item.stage.parent / "iid").touch()
            self.used = True
            return
        if target_name == "nonce":
            plan = dc.replace(self.item.plan, nonce="0" * 32)
            self.item = dc.replace(self.item, plan=plan)
        else:
            root = self.source if target_name == "source" else self.item.stage
            path = root / "extra"
            path.write_bytes(b"x" * (path.stat().st_size + 1 if path.exists() else 1))
        self.stale = True

    @rule()
    def verify(self) -> None:
        """Refuse only altered content or reservation identities on query."""
        if self.stale:
            with pytest.raises(StaleBuildError):
                self.item.verify()
        else:
            self.item.verify()

    @rule()
    def submit(self) -> None:
        """Stop a valid command at dispatch, and forbid dispatch after drift."""
        with mock.patch.object(
            cuprum.SafeCmd, "run_sync", side_effect=KeyboardInterrupt
        ) as run:
            if self.stale or self.used:
                with pytest.raises(StaleBuildError):
                    self.item.build()
                run.assert_not_called()
            else:
                with pytest.raises(KeyboardInterrupt):
                    self.item.build()
                run.assert_called_once_with(capture=False)

    def teardown(self) -> None:
        """Remove only this history's private workspace."""
        shutil.rmtree(self.workspace)
        assert not self.workspace.exists(), "Leaked history"


TestReservations = ReservationMachine.TestCase
TestReservations.settings = settings(max_examples=20, stateful_step_count=15)


def test_reuse_sequence() -> None:
    """Check that the refusal on an old reservation cannot poison a fresh one."""
    history = ReservationMachine()
    try:
        history.disturb("iid")
        history.submit()
        history.reserve()
        history.verify()
        history.submit()
    finally:
        history.teardown()


def test_foreign_stage(tmp_path: Path, reservation: Frozen) -> None:
    """Matching bytes from another attempt cannot authorize a build."""
    other = freeze(reservation.source, tmp_path, PARAMS)
    assert other.plan.fingerprint == reservation.plan.fingerprint, "Different content"
    crossed = dc.replace(reservation, stage=other.stage)
    with (
        mock.patch.object(cuprum.SafeCmd, "run_sync") as run,
        pytest.raises(StaleBuildError, match="reservation changed"),
    ):
        crossed.build()
    run.assert_not_called()


def test_special_input(tmp_path: Path, reservation: Frozen) -> None:
    """A FIFO must be rejected before attempting to open a blocking stream."""
    os.mkfifo(reservation.source / "events")
    before = set(tmp_path.iterdir())
    with pytest.raises(ValueError, match="Special build input"):
        freeze(reservation.source, tmp_path, PARAMS)
    assert set(tmp_path.iterdir()) == before, "Leaked partial stage"


def test_failed_enumeration(reservation: Frozen) -> None:
    """An unreadable directory cannot silently become an empty input set."""
    failure = PermissionError("restricted context")
    with (
        mock.patch.object(os, "scandir", side_effect=failure),
        pytest.raises(PermissionError, match="restricted context") as caught,
    ):
        tuple(image_snapshot.entries(reservation.source, b""))
    assert caught.value is failure, "Lost original enumeration failure"


def test_unclaimed_image(tmp_path: Path, reservation: Frozen) -> None:
    """A foreign service observation cannot qualify a queued worker."""
    directory = tmp_path / "state"
    with (
        ledger(directory) as store,
        pytest.raises(AssertionError, match="Image worker claim failed"),
    ):
        start_worker(store, invocation="f" * 32)
    with (
        ledger(directory) as reopened,
        mock.patch.object(Frozen, "build") as build,
    ):
        with pytest.raises(jobs.TransitionError):
            run_build(reopened, directory, reservation)
        build.assert_not_called()
        run = recover(reopened, JOB)
        assert run.state is jobs.State.QUEUED, "Foreign invocation claimed work"
        assert not run.attempts, "Unclaimed worker recorded intent"


def test_unregistered_step(tmp_path: Path, reservation: Frozen) -> None:
    """A missing step must roll back both intent and image reservation."""
    from khufu.adapters.mutation_lock import EnvironmentLocks
    from khufu.application.images import ImageWorker, execute
    from khufu.domain.ledger import Digest, LedgerError
    from tests.image_fixture import OWNER

    directory = tmp_path / "state"
    unknown = Digest.of(b"absent")
    worker = ImageWorker(OWNER, EnvironmentLocks(directory), timeout=0)
    with ledger(directory) as store:
        start_worker(store)
        with mock.patch.object(Frozen, "build") as build, pytest.raises(LedgerError):
            execute(store, worker, unknown, reservation)
        build.assert_not_called()
    with ledger(directory) as reader:
        assert not recover(reader, JOB).attempts, "Intent leaked after rollback"
        receipt = reader.image_receipt(JOB, unknown, reservation.plan.attempt)
        assert receipt is None, "Orphan receipt"
        assert not reader.events(JOB), "Uncommitted event"


def test_invalid_reservation(reservation: Frozen) -> None:
    """Never use a malformed reservation in a local image tag."""
    with pytest.raises(ValueError, match="Invalid image reservation"):
        commands.inspect_image(dc.replace(reservation.plan, nonce="a" * 31))


def test_source_drift_during_build(reservation: Frozen) -> None:
    """Reject a successful command if only the original context changed."""
    before = image_snapshot.changes(reservation.stage)

    def edit(*, capture: bool) -> mock.Mock:
        """Edit outside the frozen copy after the preflight.

        Returns
        -------
        mock.Mock
            A successful process result.
        """
        assert not capture, "Captured private command output"
        (reservation.source / "late").touch()
        return mock.Mock(exit_code=0)

    with (
        mock.patch.object(cuprum.SafeCmd, "run_sync", side_effect=edit) as command,
        mock.patch.object(commands, "verify_identity") as identity,
        pytest.raises(StaleBuildError, match="input changed"),
    ):
        reservation.build()
    command.assert_called_once_with(capture=False)
    identity.assert_not_called()
    assert image_snapshot.changes(reservation.stage) == before, "Stage changed"
