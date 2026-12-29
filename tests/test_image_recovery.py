"""Probe image visibility across SQLite connections and build contexts."""

import dataclasses as dc
import typing as typ
from unittest import mock

import pytest

from khufu.adapters.frozen import Frozen, freeze
from khufu.adapters.ledger import ledger, read_ledger
from khufu.application import job_controls
from khufu.application.job_controls import Observers
from khufu.application.jobs import advance, record_change, recover
from khufu.application.lifecycle import resume
from khufu.domain.image_receipts import ImageReceipt, Phase
from khufu.domain.images import Inputs, StaleBuildError
from khufu.domain.jobs import State, TransitionError
from khufu.domain.ledger import Job
from tests import job_fixture as graph
from tests.image_fixture import run_build, start_worker
from tests.service_fixture import ABSENT_SERVICE

if typ.TYPE_CHECKING:
    from pathlib import Path

    from khufu.domain.ledger import Digest


_SETTINGS = Inputs("linux/amd64", "Dockerfile")


@pytest.fixture
def context(tmp_path: Path) -> Path:
    """Supply an ordinary context without ignore rules.

    Returns
    -------
    Path
        Context outside the ledger and reservation directories.
    """
    source = tmp_path / "source"
    source.mkdir()
    (source / "Dockerfile").write_bytes(b"FROM scratch\nCOPY . /\n")
    return source


@pytest.fixture
def stage(tmp_path: Path, context: Path) -> Frozen:
    """Reserve independent build inputs for receipt tests.

    Returns
    -------
    Frozen
        A fresh reservation with a real staging directory.
    """
    return freeze(context, tmp_path, _SETTINGS)


def test_recovery_snapshot(tmp_path: Path, stage: Frozen) -> None:
    """Completion between the receipt and event reads must not mix snapshots."""
    directory = tmp_path / "db"
    key = graph.JOB, graph.STEP, stage.plan.attempt
    with ledger(directory) as writer:
        start_worker(writer)
        with (
            mock.patch.object(Frozen, "build", side_effect=InterruptedError),
            pytest.raises(InterruptedError),
        ):
            run_build(writer, directory, stage)
        with read_ledger(directory) as reader:
            verify = reader._verify

            def finish(job: Digest, step: Digest, receipt: ImageReceipt) -> None:
                """Commit a matching outcome before the observer reads history."""
                assert receipt.phase is Phase.DISPATCHING, "Wrong initial phase"
                result = dc.replace(receipt, phase=Phase.FAILED, exit_code=125)
                outcome = result.observation(step)
                assert outcome, "Missing test outcome"
                with writer.transaction():
                    record_change(writer, job, recover(writer, job), outcome)
                    writer.save_image(job, step, result)
                verify(job, step, receipt)

            with mock.patch.object(reader, "_verify", side_effect=finish) as hook:
                pending = reader.image_receipt(*key)
                hook.assert_called_once()
            assert pending, "Missing snapshot"
            assert pending.phase is Phase.DISPATCHING, "Mixed receipt versions"
            current = reader.image_receipt(*key)
            assert current, "Lost completion"
            assert current.exit_code == 125, "Read snapshot never refreshed"
            assert not hasattr(reader, "save_image"), "Reader can write"


def test_excluded_controls(tmp_path: Path, context: Path) -> None:
    """Preserve the recipe and rules even under excluded ancestors."""
    recipe = context / "nested/Dockerfile"
    recipe.parent.mkdir()
    (context / "Dockerfile").rename(recipe)
    ignore = recipe.with_name("Dockerfile.containerignore")
    ignore.write_bytes(b"nested/\n")
    (recipe.parent / "other").touch()
    build = freeze(context, tmp_path, Inputs("linux/amd64", "nested/Dockerfile"))
    copied = build.stage / "nested"
    assert sorted(p.name for p in copied.iterdir()) == [recipe.name, ignore.name], (
        "Lost required inputs or retained an excluded sibling"
    )
    ignore.write_bytes(b"nested/\n# changed\n")
    with pytest.raises(StaleBuildError, match="input changed"):
        build.verify()


def test_ambiguous_class(tmp_path: Path, context: Path) -> None:
    """Do not apply Python negation to a Buildah literal exclamation mark."""
    (context / ".containerignore").write_bytes(b"src/[!a]*\n")
    with pytest.raises(ValueError, match="Unsupported ignore"):
        freeze(context, tmp_path, _SETTINGS)


def test_nonce_collision(tmp_path: Path, context: Path) -> None:
    """A repeated allocator result must not overwrite an existing reservation."""
    import uuid

    allocate = mock.Mock(return_value=uuid.UUID(int=42))
    first = freeze(context, tmp_path, _SETTINGS, allocate=allocate)
    expected = "localhost/khufu/build:0000000000000000000000000000002a"
    assert first.plan.name == expected, "Allocator ignored"
    with pytest.raises(FileExistsError):
        freeze(context, tmp_path, _SETTINGS, allocate=allocate)
    first.verify()


@pytest.mark.parametrize("field", ["name", "argument_digest"])
def test_changed_declaration(tmp_path: Path, context: Path, field: str) -> None:
    """Reject substituted references before recording intent."""
    one = freeze(context, tmp_path, _SETTINGS)
    two = freeze(context, tmp_path, Inputs("linux/amd64", "Dockerfile", (("A", "B"),)))
    other = dc.replace(one.plan, **{field: getattr(two.plan, field)})
    with pytest.raises(StaleBuildError, match="declaration changed"):
        dc.replace(one, plan=other).verify()


def test_illegal_phase_changes(stage: Frozen) -> None:
    """Require one dispatch and make either terminal state irreversible."""
    from khufu.domain.ledger import LedgerError

    reserved = ImageReceipt.reserve(stage.plan)
    pending = reserved.advance(Phase.DISPATCHING)
    failed = pending.advance(Phase.FAILED, exit_code=1)
    succeeded = pending.advance(Phase.SUCCEEDED, identity="sha256:" + "0" * 64)
    with pytest.raises(LedgerError, match="illegal image transition"):
        reserved.advance(Phase.FAILED, exit_code=1)
    for receipt in (pending, failed, succeeded):
        for target in (Phase.RESERVED, Phase.DISPATCHING):
            with pytest.raises(LedgerError, match="illegal image transition"):
                receipt.advance(target)


def test_missing_identity_after_success(tmp_path: Path, stage: Frozen) -> None:
    """A broken adapter returning no identity must not record a definite failure."""
    from khufu.domain.ledger import LedgerError

    directory = tmp_path / "db"
    with ledger(directory) as store:
        start_worker(store)
        with (
            mock.patch.object(Frozen, "build", return_value=None),
            pytest.raises(LedgerError, match="invalid image receipt"),
        ):
            run_build(store, directory, stage)
    expected = ImageReceipt.reserve(stage.plan).advance(Phase.DISPATCHING)
    with read_ledger(directory) as reader:
        assert (
            reader.image_receipt(graph.JOB, graph.STEP, expected.attempt) == expected
        ), "Invented a definite outcome"


@pytest.mark.parametrize(
    "rule",
    ["foo+", "(foo)", "foo|bar", "foo{2}", "a**b"]
    + [" /foo", "\t/foo", "/ foo", "foo /", "foo/ ", "! /foo", " !/foo"]
    + ["\ufeff/foo", "\ufefffoo", "\ufeff#foo", "\ufeff!/foo", "foo\n\ufeff/bar"]
    + [" #foo", "\t#foo", "foo\n !foo", "foo\n! foo", "foo ", " foo"]
    + ["//foo", "foo//", "././foo", "foo/.", "foo\n.", "foo\n!././foo", "foo\n!//foo"]
    + [f"foo{sep}bar\n" for sep in "\r\v\f\x1c\x1d\x1e\x85\u2028\u2029"],
)
def test_unsupported_matcher(tmp_path: Path, context: Path, rule: str) -> None:
    """Refuse rules that Buildah and Python may interpret differently."""
    (context / ".containerignore").write_text(rule, encoding="utf-8")
    with pytest.raises(ValueError, match="Unsupported ignore"):
        freeze(context, tmp_path, _SETTINGS)


@pytest.mark.parametrize("result", ["digest", "success", "failure"])
def test_image_resume(tmp_path: Path, stage: Frozen, result: str) -> None:
    """Reopen the image and event together after interruption and rollback."""
    directory = tmp_path / "db"
    key = graph.JOB, graph.STEP, stage.plan.attempt
    with ledger(directory) as store:
        start_worker(store)
        with (
            mock.patch.object(Frozen, "build", side_effect=InterruptedError),
            pytest.raises(InterruptedError),
        ):
            run_build(store, directory, stage)
        job = store.lookup(Job, graph.JOB)
        pending = store.image_receipt(*key)
        assert job, "Missing interrupted job"
        assert pending, "Missing interrupted build"
        advance(store, graph.JOB, State.INTERRUPTED)
        terminal = (
            pending.advance(Phase.FAILED, exit_code=125)
            if result == "failure"
            else pending.advance(Phase.SUCCEEDED, identity="sha256:" + "a" * 64)
        )
        checks = Observers(
            inspect=lambda _: ABSENT_SERVICE,
            observe=lambda intent: terminal.observation(intent.step),
        )
        if result != "digest":
            foreign = dc.replace(terminal, name=terminal.name + "-other")
            with pytest.raises(TransitionError):
                resume(
                    store, job, observers=dc.replace(checks, image=lambda _: foreign)
                )
            checks = dc.replace(checks, image=lambda _: terminal)
            with (
                mock.patch.object(store, "save_image", side_effect=InterruptedError),
                pytest.raises(InterruptedError),
            ):
                resume(store, job, observers=checks)
            with read_ledger(directory) as reader:
                assert reader.image_receipt(*key) == pending, "Partial commit"
        resume(store, job, observers=checks)
    with read_ledger(directory) as reader:
        expected = pending if result == "digest" else terminal
        assert reader.image_receipt(*key) == expected, "Receipt mismatch"
        attempt = recover(reader, graph.JOB).attempts[-1]
        assert attempt.outcome == expected.observation(graph.STEP), "Wrong history"


def test_newline_path(tmp_path: Path, context: Path) -> None:
    """Refuse a recursive match that omits an input visible to Buildah."""
    (context / ".containerignore").write_text("**/foo\n", encoding="utf-8")
    nested = context / "line\nbreak"
    nested.mkdir()
    (nested / "foo").write_bytes(b"visible")
    with pytest.raises(ValueError, match="Unsupported newline"):
        freeze(context, tmp_path, _SETTINGS)


def test_concurrent_recovery(tmp_path: Path, stage: Frozen) -> None:
    """Commit through a second connection between history and receipt reads."""
    directory = tmp_path / "db"
    with ledger(directory) as store, ledger(directory) as rival:
        start_worker(store)
        with (
            mock.patch.object(Frozen, "build", side_effect=InterruptedError),
            pytest.raises(InterruptedError),
        ):
            run_build(store, directory, stage)
        job = store.lookup(Job, graph.JOB)
        assert job, "Missing interrupted job"
        advance(store, graph.JOB, State.INTERRUPTED)
        key = graph.JOB, graph.STEP, stage.plan.attempt
        original = store.image_receipt
        checks = Observers(
            inspect=lambda _: ABSENT_SERVICE,
            image=lambda prior: prior.advance(Phase.FAILED, exit_code=125),
        )

        def race(*_args: object) -> ImageReceipt | None:
            """Complete the other recovery first.

            Returns
            -------
            ImageReceipt | None
                The receipt visible after the competing commit.
            """
            resume(rival, job, observers=checks)
            return original(*key)

        observer = mock.Mock(side_effect=AssertionError("Observed stale attempt"))
        with mock.patch.object(store, "image_receipt", side_effect=race) as read:
            resume(store, job, observers=dc.replace(checks, image=observer))
        read.assert_called_once_with(*key)
        observer.assert_not_called()
        receipt = original(*key)
        assert receipt, "Missing receipt"
        assert receipt.phase is Phase.FAILED, "Lost rival outcome"


@pytest.mark.parametrize(
    ("rules", "include_foo"),
    [
        (b"#foo\n", True),
        (b"/foo\r\n", False),
        (b"./foo\n", False),
        (b"foo\n!./foo\n", True),
        (b"foo/\n", False),
        (b"foo\n!/foo\n", True),
        (b"foo\r\n!foo\n", True),
        (b"foo\n!/foo\nfoo\n", False),
        (b"foo\n#foo\n!foo\n", True),
        (b"foo\n!foo\n/foo\n", False),
        (b"foo\nfoo\n!foo\n", True),
        (b"foo\n!foo\nfoo\n", False),
    ],
)
def test_builder_selection(
    tmp_path: Path, context: Path, rules: bytes, *, include_foo: bool
) -> None:
    """Compare frozen membership with the observed rootless builder exports."""
    (context / ".containerignore").write_bytes(rules)
    probes = {"foo", "#foo", "bar", "keep"}
    for name in probes:
        (context / name).touch()
    copied = freeze(context, tmp_path, _SETTINGS).stage
    actual = probes.intersection(p.name for p in copied.iterdir())
    expected = probes if include_foo else probes - {"foo"}
    assert actual == expected, "Frozen inputs diverged from builder selection"


def test_resume_requires_terminal_image(tmp_path: Path, stage: Frozen) -> None:
    """A legal successor without an outcome must never reach the history writer."""
    directory = tmp_path / "db"
    prior = ImageReceipt.reserve(stage.plan)
    pending = prior.advance(Phase.DISPATCHING)
    assert pending.observation(graph.STEP) is None, "Unexpected terminal evidence"
    observer = mock.Mock(return_value=pending)
    checks = Observers(inspect=lambda _: ABSENT_SERVICE, image=observer)
    with ledger(directory) as store:
        start_worker(store)
        job = store.lookup(Job, graph.JOB)
        assert job, "Missing worker job"
        intent = prior.intent(graph.STEP)
        with store.transaction():
            record_change(store, graph.JOB, recover(store, graph.JOB), intent)
            store.save_image(graph.JOB, graph.STEP, prior)
        advance(store, graph.JOB, State.INTERRUPTED)
        # A late rejection would raise the same error. Distinguish it by call count.
        with (
            mock.patch.object(
                job_controls, "_record_outcomes", side_effect=TransitionError
            ) as writer,
            pytest.raises(TransitionError),
        ):
            resume(store, job, observers=checks)
        observer.assert_called_once_with(prior)
        writer.assert_not_called()
    with read_ledger(directory) as reader:
        assert reader.image_receipt(graph.JOB, graph.STEP, prior.attempt) == prior, (
            "Nonterminal observation replaced the reservation"
        )
        latest = recover(reader, graph.JOB).latest(graph.STEP)
        assert latest, "Missing intent"
        assert latest.intent == intent, "Attempt changed"
        assert latest.outcome is None, "Recorded an unconfirmed outcome"
