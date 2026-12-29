"""Verify private file publication and explicit client selection."""

import asyncio
import errno
import os
import stat
from pathlib import Path
from unittest import mock

import cuprum
import pytest
from cmd_mox import CmdMox
from hypothesis import given
from hypothesis import strategies as st

from khufu.adapters.commands import ClusterTarget, namespace_query, release_status
from khufu.adapters.private_kubeconfig import publish, select, selectors
from khufu.schemas.envelope import Failure
from tests.test_client_document import document


@pytest.fixture
def target(tmp_path: Path) -> ClusterTarget:
    """Supply a fresh target without cluster credentials.

    Returns
    -------
    ClusterTarget
        A candidate path under the test-owned directory.
    """
    return ClusterTarget(str(tmp_path / "env" / "kubeconfig"), "kind-test")


def _refused(outcome: Failure | ClusterTarget | None) -> None:
    """Check policy classification without printing foreign inputs."""
    assert isinstance(outcome, Failure), "Unsafe target accepted"
    assert outcome.exit == 6, "Wrong policy exit"
    assert outcome.code == "UNSAFE_TARGET", "Unexpected code"
    assert "foreign" not in repr(outcome), "Rejected selector leaked"


def test_publish(target: ClusterTarget) -> None:
    """Only a complete owner-only file becomes selectable."""
    path = Path(target.kubeconfig)
    _refused(select(target, {}))
    assert publish(target, document(target.context)) is None, "Publication refused"
    assert stat.S_IMODE(path.stat().st_mode) == 0o600, "Wrong mode"
    assert stat.S_IMODE(path.parent.stat().st_mode) == 0o700, "Public parent"
    assert path.read_bytes() == document(target.context), "Incomplete publication"
    assert select(target, {}, context=target.context) == target, "Wrong selection"
    _refused(publish(target, b"second"))
    assert path.read_bytes() == document(target.context), "Overwrote private file"
    assert list(path.parent.iterdir()) == [path], "Pending file survived"


@pytest.mark.parametrize(
    "kind",
    ["file", "parent", "hardlink", "fifo", "mode", "directory", "empty"],
)
def test_unsafe(target: ClusterTarget, tmp_path: Path, kind: str) -> None:
    """Refuse links, unsafe modes and non-regular objects without changing them."""
    path = Path(target.kubeconfig)
    foreign = tmp_path / "foreign"
    foreign.write_bytes(b"untouched")
    foreign.chmod(0o600)
    path.parent.mkdir(mode=0o700)
    match kind:
        case "file":
            path.symlink_to(foreign)
        case "parent":
            path.parent.rmdir()
            path.parent.symlink_to(tmp_path)
        case "hardlink":
            path.hardlink_to(foreign)
        case "fifo":
            os.mkfifo(path, mode=0o600)
        case "directory":
            path.parent.chmod(0o750)
        case "mode":
            path.write_bytes(b"public")
            path.chmod(0o640)
        case "empty":
            path.touch(mode=0o600)
    _refused(select(target, {}))
    _refused(publish(target, b"new"))
    assert foreign.read_bytes() == b"untouched", "Followed foreign path"


def test_ambient(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Even a recorded path pointing at the default config is ineligible."""
    monkeypatch.setenv("HOME", str(tmp_path))
    path = tmp_path / ".kube" / "config"
    path.parent.mkdir(mode=0o700)
    path.write_bytes(b"untouched")
    path.chmod(0o600)
    ambient = ClusterTarget(str(path), "kind-test")
    with mock.patch("os.open", side_effect=AssertionError):
        _refused(publish(ambient, b"new"))
        _refused(select(ambient, {}))
    assert path.read_bytes() == b"untouched", "Ambient configuration changed"


@pytest.mark.parametrize("injection", ["file_sync", "link", "empty"])
def test_interrupted(
    target: ClusterTarget, injection: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Clean up only private staging files after an unsuccessful attempt."""
    path = Path(target.kubeconfig)
    if injection == "file_sync":
        monkeypatch.setattr(os, "fsync", mock.Mock(side_effect=OSError))
    if injection == "link":
        monkeypatch.setattr(os, "link", mock.Mock(side_effect=OSError))
    result = publish(target, b"" if injection == "empty" else b"fixture")
    assert isinstance(result, Failure), "Interrupted publication succeeded"
    expected = 6 if injection == "empty" else 7
    assert result.exit == expected, "Wrong failure category"
    assert not list(path.parent.iterdir()), "Partial publication"


def test_atomic(target: ClusterTarget, monkeypatch: pytest.MonkeyPatch) -> None:
    """Observe the private staged inode before the publication link."""
    path = Path(target.kubeconfig)
    sync = os.fsync
    observed = []

    def inspect(fd: int) -> None:
        """Observe the file and directory synchronization barriers."""
        info = os.fstat(fd)
        observed.append(stat.S_IMODE(info.st_mode))
        if stat.S_ISREG(info.st_mode):
            assert not path.exists(), "Published before synchronization"
            assert info.st_size == len(b"complete"), "Not fully flushed"
        sync(fd)

    monkeypatch.setattr(os, "fsync", inspect)
    assert publish(target, b"complete") is None, "Publication failed"
    assert observed == [0o600, 0o700], "Wrong barriers or mode"


@given(
    st.sampled_from(["KUBECONFIG", "HELM_KUBECONTEXT", "context"]), st.text(max_size=60)
)
def test_conflicting_selectors(key: str, suffix: str) -> None:
    """Reject each foreign selector independently before any file access."""
    recorded = ClusterTarget("/never/open/kubeconfig", "kind-test")
    value = "foreign" + suffix
    supplied = value if key == "context" else None
    inherited = {} if supplied else {key: value}
    with mock.patch("os.open", side_effect=AssertionError):
        _refused(select(recorded, inherited, context=supplied))


@pytest.fixture
def installed(target: ClusterTarget) -> ClusterTarget:
    """Publish a valid non-secret fixture.

    Returns
    -------
    ClusterTarget
        An existing private file.
    """
    assert publish(target, document(target.context)) is None, "Missing control file"
    return target


def test_client_commands(installed: ClusterTarget) -> None:
    """Require the recorded target in both client vectors and selector maps."""
    expected = {
        "KUBECONFIG": installed.kubeconfig,
        "HELM_KUBECONTEXT": installed.context,
    }
    selected = select(installed, {**expected, "HELM_KUBEAPISERVER": "foreign"})
    assert isinstance(selected, ClusterTarget), "Matching selectors rejected"
    environment = selectors(selected)
    assert environment == expected, "Unexpected inherited overrides"
    config = ("--kubeconfig", installed.kubeconfig)
    kube = ("get", "namespace", "episodic", *config, "--context", installed.context)
    helm = (
        "status",
        "ghillie",
        "--namespace",
        "reports",
        *config,
        "--kube-context",
        installed.context,
    )
    with CmdMox() as mox:
        mox.mock("kubectl").with_args(*kube).with_env(expected).returns(stdout="first")
        mox.mock("helm").with_args(*helm).with_env(expected).returns(stdout="second")
        mox.replay()
        clients = (
            namespace_query(selected, "episodic"),
            release_status(selected, "reports", "ghillie"),
        )
        context = cuprum.ExecutionContext(env=environment)
        results = [asyncio.run(client.run(context=context)) for client in clients]
    assert [r.exit_code for r in results] == [0, 0], "Probe failed"
    assert [r.stdout for r in results] == ["first", "second"], "Client did not run"


def test_ancestor(tmp_path: Path, installed: ClusterTarget) -> None:
    """A valid file reached through an alias is still unsafe."""
    link = tmp_path / "link"
    link.symlink_to(tmp_path)
    alias = ClusterTarget(str(link / "env" / "kubeconfig"), installed.context)
    _refused(select(alias, {}))
    _refused(publish(alias, b"new"))
    assert select(installed, {}) == installed, "Original file invalidated"


def test_replacement(target: ClusterTarget, monkeypatch: pytest.MonkeyPatch) -> None:
    """A swapped staging file is neither published nor cleaned up by this attempt."""
    path = Path(target.kubeconfig)

    def replace(_fd: int) -> None:
        """Substitute an unrelated inode during the first synchronization."""
        (pending,) = path.parent.iterdir()
        pending.unlink()
        pending.write_bytes(b"other")
        pending.chmod(0o600)

    monkeypatch.setattr(os, "fsync", replace)
    _refused(publish(target, b"fixture"))
    assert not path.exists(), "Foreign file published"
    (other,) = path.parent.iterdir()
    assert other.read_bytes() == b"other", "Deleted another attempt"


def test_owner(installed: ClusterTarget, monkeypatch: pytest.MonkeyPatch) -> None:
    """Mode alone cannot substitute for matching user identity."""
    monkeypatch.setattr(os, "geteuid", mock.Mock(return_value=os.geteuid() + 1))
    _refused(select(installed, {}))


@pytest.mark.parametrize("mode", [0o770, 0o707])
def test_replaceable_ancestor(
    tmp_path: Path, installed: ClusterTarget, mode: int
) -> None:
    """Refuse a replaceable directory even when the file is private."""
    tmp_path.chmod(mode)
    try:
        _refused(select(installed, {}))
        other = ClusterTarget(str(tmp_path / "new" / "kubeconfig"), installed.context)
        _refused(publish(other, b"fixture"))
        assert not (tmp_path / "new").exists(), "Created an unsafe directory"
    finally:
        tmp_path.chmod(0o700)


def test_directory_sync(target: ClusterTarget, monkeypatch: pytest.MonkeyPatch) -> None:
    """Require reconciliation when the complete destination may survive."""
    sync = os.fsync

    def interrupt(fd: int) -> None:
        """Fail only after publication.

        Raises
        ------
        OSError
            For the directory barrier.
        """
        if stat.S_ISDIR(os.fstat(fd).st_mode):
            raise OSError
        sync(fd)

    monkeypatch.setattr(os, "fsync", interrupt)
    result = publish(target, b"fixture")
    assert isinstance(result, Failure), "Missed directory sync failure"
    assert result.exit == 10, "Uncertain outcome reported as refusal"
    _refused(publish(target, b"replacement"))
    assert Path(target.kubeconfig).read_bytes() == b"fixture", "Retry replaced file"


def test_selection_io_failure(installed: ClusterTarget) -> None:
    """Preserve infrastructure failure when opening a valid private file."""
    original = os.open

    def fault(path: str, flags: int, *, dir_fd: int | None = None) -> int:
        """Fail only the descriptor-relative probe of the final component.

        Returns
        -------
        int
            An actual descriptor for each ancestor.

        Raises
        ------
        OSError
            On the kubeconfig open.
        """
        if path == "kubeconfig":
            raise OSError(errno.EIO, "foreign")
        return original(path, flags, dir_fd=dir_fd)

    with mock.patch("os.open", side_effect=fault):
        result = select(installed, {})
    assert isinstance(result, Failure), "I/O failure ignored"
    assert result.exit == 7, "I/O failure misclassified"
    assert result.code == "SELECTION_FAILED", "Selection failure lost"
    assert "foreign" not in repr(result), "Raw failure leaked"
    assert select(installed, {}) == installed, "Fault altered the target"


def test_foreign_ancestor(tmp_path: Path, installed: ClusterTarget) -> None:
    """Refuse an otherwise safe ancestor owned by an unrelated user."""
    ancestor = tmp_path.stat()
    original = os.fstat

    def foreign_owner(fd: int) -> os.stat_result:
        """Change only the owner of the test directory.

        Returns
        -------
        os.stat_result
            Real metadata except for the simulated foreign owner.
        """
        info = original(fd)
        if not os.path.samestat(info, ancestor):
            return info
        fields = list(info)
        fields[stat.ST_UID] = os.geteuid() + 1
        return os.stat_result(fields)

    other = ClusterTarget(str(tmp_path / "other" / "kubeconfig"), installed.context)
    with mock.patch("os.fstat", side_effect=foreign_owner):
        _refused(select(installed, {}))
        _refused(publish(other, b"fixture"))
    assert not Path(other.kubeconfig).parent.exists(), "Published under foreign owner"
