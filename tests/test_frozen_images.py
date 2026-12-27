"""Verify the frozen input set, build identity and interruption boundaries."""

import dataclasses as dc
import os
import typing as typ
from concurrent.futures import ThreadPoolExecutor
from unittest import mock

import pytest
from cmd_mox import CmdMox, Invocation

from khufu.adapters.commands import images as commands
from khufu.adapters.frozen import Frozen, freeze
from khufu.adapters.ledger import ledger
from khufu.application.jobs import recover
from khufu.domain import jobs
from khufu.domain.images import Inputs, StaleBuildError
from tests.image_fixture import run_build, start_worker
from tests.job_fixture import JOB, STEP

if typ.TYPE_CHECKING:
    from pathlib import Path


PARAMS = Inputs("linux/amd64", "Dockerfile", (("TARGET", "preview"),))
IID = "sha256:" + "4" * 64


@pytest.fixture
def source(tmp_path: Path) -> Path:
    """Create a small working context.

    Returns
    -------
    Path
        Root containing the recipe, untracked data and links.
    """
    root = tmp_path / "src"
    root.mkdir()
    (root / "Dockerfile").write_bytes(b"FROM scratch\nCOPY . /\n")
    (root / "dirty").write_bytes(b"modified")
    (root / "untracked").write_bytes(b"untracked")
    (root / "nested").mkdir()
    (root / "nested/link").symlink_to("../dirty")
    return root


def test_parallel(tmp_path: Path, source: Path) -> None:
    """Identical input content still requires disjoint reservations."""
    with ThreadPoolExecutor(max_workers=2) as pool:
        a, b = list(pool.map(lambda _: freeze(source, tmp_path, PARAMS), range(2)))
    assert a.plan.fingerprint == b.plan.fingerprint, "Unstable digest"
    assert a.stage != b.stage, "Shared stage"
    assert a.plan.name != b.plan.name, "Shared name"
    assert a.archive != b.archive, "Shared archive"
    assert not a.archive.exists(), "Premature export"
    assert (a.stage / "nested/link").is_symlink(), "Link flattened"


@pytest.mark.parametrize(
    "change",
    [
        "untracked",
        "dirty",
        "Dockerfile",
        "addition",
        "rename",
        "delete",
        "mode",
        "symlink",
        "ignore",
    ],
)
def test_inputs(tmp_path: Path, source: Path, change: str) -> None:
    """Each independent source mutation must invalidate the plan."""
    first = freeze(source, tmp_path, PARAMS)
    dirty = source / "dirty"
    match change:
        case "rename":
            dirty.rename(source / "moved")
        case "delete":
            (source / "untracked").unlink()
        case "mode":
            dirty.chmod(0o700)
        case "symlink":
            (source / "nested/link").unlink()
            (source / "nested/link").symlink_to("../untracked")
        case "ignore":
            (source / ".dockerignore").write_bytes(b"untracked")
        case _:
            (source / change).write_bytes(b"other")
    with pytest.raises(StaleBuildError):
        first.verify()


@pytest.mark.parametrize("stage", [True, False])
def test_prebuild(tmp_path: Path, source: Path, *, stage: bool) -> None:
    """An altered stage or source cannot reach the first external effect."""
    frozen = freeze(source, tmp_path, PARAMS)
    target = frozen.stage if stage else source
    (target / "untracked").write_bytes(b"replacement")
    with (
        ledger(tmp_path / "state") as store,
        mock.patch.object(
            type(frozen), "build", side_effect=AssertionError("Premature build")
        ) as sentinel,
    ):
        start_worker(store)
        with pytest.raises(StaleBuildError):
            run_build(store, tmp_path / "state", frozen)
        sentinel.assert_not_called()
        assert not recover(store, JOB).attempts, "Unexpected intent"


def test_reject_escape(tmp_path: Path, source: Path) -> None:
    """An external symlink is never read into a context."""
    (source / "escape").symlink_to(tmp_path)
    with pytest.raises(ValueError, match="link"):
        freeze(source, tmp_path, PARAMS)


def test_settings(tmp_path: Path, source: Path) -> None:
    """Both platform and public argument changes invalidate the old identity."""
    original = freeze(source, tmp_path, PARAMS).plan.fingerprint
    other = dc.replace(PARAMS, platform="linux/arm64")
    arm = freeze(source, tmp_path, other).plan.fingerprint
    bare = freeze(
        source, tmp_path, Inputs("linux/amd64", "Dockerfile")
    ).plan.fingerprint
    assert len({original, arm, bare}) == 3, "Platform or argument collision"
    revised = dc.replace(PARAMS, arguments=(("TARGET", "release"),))
    changed = freeze(source, tmp_path, revised).plan.fingerprint
    assert changed not in {original, arm, bare}, "Argument value omitted"


def test_ignore_order(tmp_path: Path, source: Path) -> None:
    """Reproduce the observed root and recipe-specific precedence."""
    names = (
        "Dockerfile.dockerignore",
        "Dockerfile.containerignore",
        ".containerignore",
        ".dockerignore",
    )
    for n, name in enumerate(names):
        (source / name).write_text(f"hide{n}\n*.py[cod]\n", encoding="utf-8")
        (source / f"hide{n}").touch()
    (source / ".git").mkdir()
    (source / ".git/description").touch()
    (source / "test.pyc").touch()
    (source / "nested/test.pyc").touch()
    (source / "nested/.containerignore").write_bytes(b"test.pyc")
    for n, name in enumerate(names):
        stage = freeze(source, tmp_path, PARAMS).stage
        expected = {f"hide{i}" for i in range(len(names)) if i != n}
        retained = {file.name for file in stage.glob("hide*")}
        assert retained == expected, f"Wrong precedence for {name}"
        assert not (stage / "test.pyc").exists(), "Root glob lost"
        assert (stage / "nested/test.pyc").is_file(), "Nested rules applied"
        assert (stage / ".git/description").is_file(), "Unexpected VCS filter"
        (source / name).unlink()


@pytest.mark.parametrize("exit_code", [0, 9])
def test_command(tmp_path: Path, source: Path, exit_code: int) -> None:
    """Inspect committed intent from the real intercepted build boundary."""
    frozen = freeze(source, tmp_path, PARAMS)
    plan = frozen.plan
    iid = frozen.stage.parent / "iid"
    state = tmp_path / "state"
    args = (
        "--remote=false",
        "build",
        "--pull=never",
        "--platform",
        "linux/amd64",
        "--file",
        str(frozen.stage / "Dockerfile"),
        "--tag",
        plan.name,
        "--iidfile",
        str(iid),
        "--build-arg=TARGET=preview",
        str(frozen.stage),
    )
    inspect = ("--remote=false", "image", "inspect", "--format", "{{.Id}}", plan.name)
    seen = []

    def intercept(call: Invocation) -> tuple[str, str, int]:
        """Simulate only the two expected command responses.

        Returns
        -------
        tuple[str,str,int]
            A command response without invoking an engine.
        """
        seen.append(tuple(call.args))
        if tuple(call.args) == args:
            with ledger(state) as reader:
                (attempt,) = recover(reader, JOB).attempts
                assert attempt.phase is jobs.Phase.INTENT_RECORDED, "Missing intent"
                assert attempt.intent.attempt == plan.attempt, "Foreign reservation"
            if not exit_code:
                iid.write_text(IID, encoding="ascii")
            return "", "canary", exit_code
        return IID[7:] + "\n", "", 0

    with ledger(state) as store, CmdMox() as mox:
        start_worker(store)
        mox.mock("podman").with_stdin("").times(1 if exit_code else 2).runs(intercept)
        mox.replay()
        identity = run_build(store, state, frozen)
    assert seen == ([args] if exit_code else [args, inspect]), "Build vectors changed"
    assert identity == (None if exit_code else IID), "Image identity drift"
    if not exit_code:
        assert identity == iid.read_text(encoding="ascii"), "Lost observed ID"
    with ledger(state) as reader:
        receipt = reader.image_receipt(JOB, STEP, plan.attempt)
        assert receipt is not None, "Missing receipt"
        assert receipt.exit_code == (exit_code or None), "Unexpected status"
        assert "preview" not in repr(receipt), "Exposed argument"
        assert "canary" not in repr(receipt), "Exposed stderr"
        result = recover(reader, JOB).attempts[0].outcome
        assert result is not None, "Missing observed outcome"
        if exit_code:
            assert result.result == jobs.Result.FAILURE, "Failure lost"
        else:
            assert result.result == jobs.Result.SUCCESS, "Success lost"
        assert result.attempt == plan.attempt, "Foreign observation"


def test_interrupted(tmp_path: Path, source: Path) -> None:
    """A lost response must not be interpreted as a known failure."""
    frozen = freeze(source, tmp_path, PARAMS)
    with ledger(tmp_path / "state") as store:
        start_worker(store)
        with (
            mock.patch.object(type(frozen), "build", side_effect=KeyboardInterrupt),
            pytest.raises(KeyboardInterrupt),
        ):
            run_build(store, tmp_path / "state", frozen)
        assert recover(store, JOB).attempts[0].outcome is None, "Invented observation"
        with pytest.raises(jobs.TransitionError):
            run_build(store, tmp_path / "state", frozen)


def test_simultaneous(tmp_path: Path, source: Path) -> None:
    """Each worker verifies a separate identity against its own reservation."""
    builds = [freeze(source, tmp_path, PARAMS) for _ in range(2)]
    ids = {b.plan.name: str(i) * 64 for i, b in enumerate(builds, 1)}

    def intercept(call: Invocation) -> tuple[str, str, int]:
        """Associate each mock reply with the submitted tag.

        Returns
        -------
        tuple
            Identity for the exact tag.
        """
        args = call.args
        if args[1] == "build":
            target = next(
                b for b in builds if b.plan.name == args[args.index("--tag") + 1]
            )
            assert args[-1] == str(target.stage), "Crossed contexts"
            (target.stage.parent / "iid").write_text(
                ids[target.plan.name], encoding="ascii"
            )
            return "", "", 0
        return ids[args[-1]], "", 0

    def worker(build: Frozen) -> str | None:
        """Submit against an independent worker ledger.

        Returns
        -------
        str | None
            Verified image identifier.
        """
        with ledger(build.stage.parent / "state") as store:
            start_worker(store)
            return run_build(store, build.stage.parent / "state", build)

    with CmdMox() as mox, ThreadPoolExecutor(max_workers=2) as pool:
        mox.mock("podman").times(4).runs(intercept)
        mox.replay()
        results = list(pool.map(worker, builds))
    for build, identity in zip(builds, results, strict=True):
        expected = "sha256:" + ids[build.plan.name]
        assert identity == expected, "Wrong worker result"
        with ledger(build.stage.parent / "state") as reader:
            receipt = reader.image_receipt(JOB, STEP, build.plan.attempt)
            assert receipt, "Missing worker receipt"
            assert receipt.identity == expected, "Crossed receipts"


@pytest.mark.parametrize(
    ("inspection", "reason"),
    [
        ((IID, "9" * 64, 0), "identity mismatch"),
        (("A" * 64, "A" * 64, 0), "Unconfirmed build identity"),
        ((IID, IID, 1), "Unconfirmed build identity"),
    ],
)
def test_unconfirmed_identity(
    tmp_path: Path, source: Path, inspection: tuple[str, str, int], reason: str
) -> None:
    """A successful build alone cannot establish local image ownership."""
    written, observed, status = inspection
    build = freeze(source, tmp_path, PARAMS)

    def intercept(call: Invocation) -> tuple[str, str, int]:
        """Answer both stages of the independent check.

        Returns
        -------
        tuple
            The requested build or inspection result.
        """
        if call.args[1] == "build":
            (build.stage.parent / "iid").write_text(written, encoding="ascii")
            return "", "", 0
        return observed, "", status

    with CmdMox() as mox:
        mox.mock("podman").times(2).runs(intercept)
        mox.replay()
        with pytest.raises(RuntimeError, match=reason):
            build.build()


@pytest.mark.parametrize(
    ("platform", "recipe", "option", "reason"),
    [
        ("linux/amd64", "../Dockerfile", ("X", "ok"), "relative recipe"),
        ("linux/amd64", "/Dockerfile", ("X", "ok"), "relative recipe"),
        ("linux/amd64", "./Dockerfile", ("X", "ok"), "relative recipe"),
        ("linux/amd64 --pull", "Dockerfile", ("X", "ok"), "Linux platform"),
        ("linux/amd64", "Dockerfile", ("--tag", "ok"), "Malformed build option"),
        ("linux/amd64", "Dockerfile", ("X", "a\0b"), "Malformed build option"),
    ],
)
def test_invalid_inputs(
    platform: str, recipe: str, option: tuple[str, str], reason: str
) -> None:
    """Reject ambiguous paths and options before computing a fingerprint."""
    with pytest.raises(ValueError, match=reason):
        Inputs(platform, recipe, (option,))


@pytest.mark.parametrize(
    ("name", "reason"),
    [
        ("Dockerfile", "linked build recipe"),
        (".dockerignore", "Unexpected ignore link"),
        ("Dockerfile.dockerignore", "Unexpected ignore link"),
        (".containerignore", "Unsupported ignore rule"),
    ],
)
def test_invalid_context(tmp_path: Path, source: Path, name: str, reason: str) -> None:
    """A rejected context must leave no reservation, including a partial stage."""
    item = source / name
    if name == ".containerignore":
        item.write_bytes(b"# comment\n\n../outside\n")
    else:
        item.unlink(missing_ok=True)
        item.symlink_to("dirty")
    before = set(tmp_path.iterdir())
    with pytest.raises(ValueError, match=reason):
        freeze(source, tmp_path, PARAMS)
    assert set(tmp_path.iterdir()) == before, "Reservation leaked on refusal"


def test_workspace_alias(tmp_path: Path, source: Path) -> None:
    """Refuse an apparently external stage that resolves into the build inputs."""
    alias = tmp_path / "workspace"
    alias.symlink_to(source / "nested")
    with pytest.raises(ValueError, match="Workspace inside context"):
        freeze(source, alias, PARAMS)


@pytest.mark.parametrize("setting", ["CONTAINER_HOST", "CONTAINER_CONNECTION", "root"])
def test_remote_build(
    tmp_path: Path, source: Path, monkeypatch: pytest.MonkeyPatch, setting: str
) -> None:
    """An inherited connection override cannot redirect either Podman command."""
    build = freeze(source, tmp_path, PARAMS)
    monkeypatch.setattr(os, "geteuid", lambda: 0 if setting == "root" else 1000)
    for name in ("CONTAINER_HOST", "CONTAINER_CONNECTION"):
        monkeypatch.delenv(name, raising=False)
    if setting != "root":
        monkeypatch.setenv(setting, "remote")
    with pytest.raises(ValueError, match="Local rootless Podman required"):
        commands.image_build(build.plan, build.stage)
    with pytest.raises(ValueError, match="Local rootless Podman required"):
        commands.inspect_image(build.plan)
