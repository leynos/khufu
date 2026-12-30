"""Exercise storage refusal before a ledger is created.

Combine real aliases and permissions with controlled mount metadata. The
shared refusal helper checks that unsafe paths never reach the caller.
"""

from pathlib import Path

import pytest

from khufu.application.ledger import ledger_directory
from tests.ledger_refusal import require_refusal


def test_state_home(tmp_path: Path) -> None:
    """Verify fallback, configured path and repository refusal."""
    assert ledger_directory({}, tmp_path) == tmp_path / ".local/state/khufu", (
        "Fallback path changed"
    )
    root = ledger_directory({"XDG_STATE_HOME": str(tmp_path)}, tmp_path / "elsewhere")
    assert root == tmp_path / "khufu", "XDG path ignored"
    (tmp_path / ".git").touch()
    require_refusal(root, "repository")
    assert not root.exists(), "Created directory inside repository"


def test_link_and_permissions(tmp_path: Path) -> None:
    """Do not follow aliases or repair unsafe directories silently."""
    link = tmp_path / "link"
    link.symlink_to(tmp_path)
    require_refusal(link, "unsupported")
    tmp_path.chmod(0o755)
    require_refusal(tmp_path, "permissions")
    assert not (tmp_path / "ledger.db").exists(), "Unsafe directory mutated"


@pytest.mark.parametrize("kind", ["nfs", "tmpfs"])
def test_unsupported_mount(
    kind: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Present real mount IDs but substitute an unsupported mount."""
    original = Path.read_text

    def network(path: Path, *, encoding: str) -> str:
        """Return a synthetic mount classification.

        Returns
        -------
        str
            Host metadata with synthetic mount types.
        """
        data = original(path, encoding=encoding)
        if path.name == "mountinfo":
            return "\n".join(
                line.partition(" - ")[0] + f" - {kind} server rw"
                for line in data.splitlines()
            )
        return data

    monkeypatch.setattr(Path, "read_text", network)
    require_refusal(tmp_path, "unsupported")
    assert not (tmp_path / "ledger.db").exists(), "Unsupported path mutated"


@pytest.mark.parametrize("suffix", ["", "-shm", "-wal", "-journal"])
def test_sidecar_alias(tmp_path: Path, suffix: str) -> None:
    """Reject SQLite file symlinks before creating the main file."""
    victim = tmp_path / "other"
    victim.write_bytes(b"untouched")
    alias = tmp_path / ("ledger.db" + suffix)
    alias.symlink_to(victim)
    require_refusal(tmp_path, "permissions")
    assert victim.read_bytes() == b"untouched", "Symlink target mutated"
    assert alias.is_symlink(), "Replaced alias"
    assert set(tmp_path.iterdir()) == {victim, alias}, "Created extra files"


def test_unambiguous_root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Reject relative and traversing state before creating any directory."""
    monkeypatch.chdir(tmp_path)
    require_refusal(Path("state"), "invalid ledger path")
    require_refusal(tmp_path / "alias" / ".." / "state", "invalid ledger path")
    assert not list(tmp_path.iterdir()), "Rejected paths left state behind"


@pytest.mark.parametrize("suffix", ["", "-shm", "-wal", "-journal"])
def test_hard_link(tmp_path: Path, suffix: str) -> None:
    """Owner-only files with another name cannot be trusted as private state."""
    original = tmp_path / "original"
    original.touch(mode=0o600)
    original.write_bytes(b"untouched")
    alias = tmp_path / ("ledger.db" + suffix)
    alias.hardlink_to(original)
    require_refusal(tmp_path, "linked ledger file")
    assert alias.samefile(original), "Refusal replaced the alias"
    assert original.read_bytes() == b"untouched", "Linked inode was mutated"
    assert set(tmp_path.iterdir()) == {original, alias}, "Created extra files"


def test_local_mount_under_overlay(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """An unsupported ancestor cannot disqualify an independent local mount."""
    from khufu.adapters import ledger_location
    from khufu.adapters.ledger import ledger

    mount = tmp_path / "mount"
    mount.mkdir()
    monkeypatch.setattr(
        ledger_location, "_local", lambda path: path.is_relative_to(mount)
    )
    root = mount / "state"
    with ledger(root):
        assert (root / "ledger.db").is_file(), "Local mount rejected"
    require_refusal(tmp_path / "unsupported", "unsupported")
    assert not (tmp_path / "unsupported").exists(), "Created on unsupported mount"
    (tmp_path / ".git").touch()
    require_refusal(root, "repository")


def test_bare_repository_refusal(tmp_path: Path) -> None:
    """Reject a bare repository ancestor before creating private storage."""
    (tmp_path / "HEAD").touch()
    (tmp_path / "objects").mkdir()
    root = tmp_path / "state" / "khufu"
    require_refusal(root, "repository")
    assert not root.exists(), "Created a ledger directory in a bare repository"
    assert not (root / "ledger.db").exists(), "Created a repository database"


@pytest.mark.parametrize("read_only", [False, True])
def test_changed_ancestor(tmp_path: Path, *, read_only: bool) -> None:
    """Recheck a stable path between opens without simulating a concurrent swap."""
    from khufu.adapters.ledger import ledger, read_ledger
    from khufu.application.ledger import append
    from khufu.domain.ledger import Digest, Environment

    parent = tmp_path / "trusted"
    path = parent / "state"
    owner = Environment(Digest.of(b"baseline"))
    with ledger(path) as writer:
        append(writer, owner)
    original = parent.stat()
    moved = tmp_path / "moved"
    parent.rename(moved)
    parent.symlink_to(moved, target_is_directory=True)
    before = (path / "ledger.db").read_bytes()
    require_refusal(path, "unsupported", read_only=read_only)
    assert (path / "ledger.db").read_bytes() == before, "Alias changed storage"
    assert parent.is_symlink(), "Repaired alias unexpectedly"
    with read_ledger(moved / "state") as reader:
        assert moved.samefile(parent), "Ancestor no longer reaches the same directory"
        assert moved.stat().st_ino == original.st_ino, "Changed trusted ancestor"
        assert reader.lookup(Environment, owner.environment) == owner, "Lost baseline"


def _lose_creation(winner: Path, target: Path, window: str) -> None:
    """Install a competitor at the requested boundary and trap any SQLite call."""
    from unittest import mock

    from khufu.adapters.ledger import ledger
    from khufu.domain.ledger import LedgerError

    exists = Path.exists
    touch = Path.touch

    def inspect(path: Path, *, follow_symlinks: bool = True) -> bool:
        """Install the competitor immediately after a negative result.

        Returns
        -------
        bool
            The result obtained before the competitor won.
        """
        present = exists(path, follow_symlinks=follow_symlinks)
        if path == target and not present:
            winner.rename(target)
        return present

    def compete(path: Path, *, mode: int, exist_ok: bool) -> None:
        """Install the winner just before the actual exclusive create."""
        if path == target:
            winner.rename(target)
        touch(path, mode=mode, exist_ok=exist_ok)

    race = (
        mock.patch.object(Path, "exists", inspect)
        if window == "inspection"
        else mock.patch.object(Path, "touch", compete)
    )
    with (
        race,
        mock.patch(
            "sqlite3.connect", side_effect=AssertionError("Opened winner")
        ) as connect,
        pytest.raises(LedgerError, match=r"^ledger busy$") as caught,
        ledger(target.parent),
    ):
        pytest.fail(f"Losing writer entered the ledger after {window}")
    assert not connect.mock_calls, "Losing call attempted SQL"
    assert caught.value.__suppress_context__, "Leaked creation error"


@pytest.mark.parametrize("window", ["inspection", "exclusive"])
@pytest.mark.parametrize("mode", [0o600, 0o644])
def test_competing_creation(tmp_path: Path, window: str, mode: int) -> None:
    """Refuse the losing open, then independently validate the winning file."""
    from unittest import mock

    from khufu.adapters.ledger import ledger
    from khufu.application.ledger import append
    from khufu.domain.ledger import Digest, Environment

    owner = Environment(Digest.of(b"winner"))
    seed = tmp_path / "seed"
    with ledger(seed) as writer:
        append(writer, owner)
    winner = seed / "ledger.db"
    winner.chmod(mode)
    original = winner.stat()
    contents = winner.read_bytes()
    target = tmp_path / "ledger.db"
    _lose_creation(winner, target, window)
    current = target.stat()
    assert current.st_ino == original.st_ino, "Replaced winner"
    assert current.st_mode == original.st_mode, "Changed winner permissions"
    assert target.read_bytes() == contents, "Changed winner contents"
    if mode == 0o600:
        with ledger(tmp_path) as reader:
            assert reader.lookup(Environment, owner.environment) == owner, "Lost winner"
    else:
        with mock.patch("sqlite3.connect", side_effect=AssertionError("Unsafe retry")):
            require_refusal(tmp_path, "unsafe ledger permissions")
        assert target.read_bytes() == contents, "Unsafe retry modified contents"


def test_creation_io_failure(tmp_path: Path) -> None:
    """Keep unrelated exclusive-create failures distinct from contention."""
    from unittest import mock

    from khufu.adapters.ledger import ledger
    from khufu.domain.ledger import LedgerError

    with (
        mock.patch.object(Path, "touch", side_effect=PermissionError) as create,
        pytest.raises(LedgerError, match=r"^ledger unavailable$"),
        ledger(tmp_path),
    ):
        pytest.fail(f"Opened the ledger despite {create.call_count} failed creates")
    create.assert_called_once()
    assert not tuple(tmp_path.iterdir()), "I/O failure left a ledger or sidecars"
