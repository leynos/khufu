"""Check mount classification without depending on the host's filesystem.

The location tests cover refusal through the ledger. These cases fix the exact
allowlist in khufu.adapters.ledger_mount and the single-mount rule.
"""

import typing as typ
from pathlib import Path

import pytest

from khufu.adapters.ledger_mount import is_local

if typ.TYPE_CHECKING:
    import collections.abc as cabc


def _publish(patch: pytest.MonkeyPatch, mounts: cabc.Iterable[tuple[int, str]]) -> None:
    """Report mount ID 41 for every descriptor and only the given mounts."""
    table = "\n".join(
        f"{at} 1 0:{at} / /state rw - {kind} source rw" for at, kind in mounts
    )

    def read(path: Path, *, encoding: typ.Literal["utf-8"]) -> str:
        """Serve the two kernel tables and refuse any other file.

        Returns
        -------
        str
            Synthetic descriptor or mount metadata.
        """
        if path == Path("/proc/self/mountinfo"):
            return table
        assert path.parent == Path("/proc/self/fdinfo"), f"Unexpected read: {path}"
        return "pos:\t0\nflags:\t012000000\nmnt_id:\t41\nino:\t7\n"

    patch.setattr(Path, "read_text", read)


@pytest.mark.parametrize(
    ("kind", "expected"),
    [
        ("ext4", True),
        ("xfs", True),
        ("btrfs", True),
        ("f2fs", True),
        ("zfs", True),
        ("tmpfs", False),
        ("nfs", False),
        ("nfs4", False),
        ("overlay", False),
        ("fuse.sshfs", False),
        ("unknown", False),
    ],
)
def test_filesystem_policy(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, kind: str, *, expected: bool
) -> None:
    """Classify by the opened object's mount, ignoring every other mount."""
    other = "nfs" if expected else "ext4"
    _publish(monkeypatch, [(4, other), (41, kind), (410, other)])
    assert is_local(tmp_path) is expected, f"Wrong policy for {kind}"


@pytest.mark.parametrize("mounts", [[(41, "ext4")] * 2, [(4, "ext4")]])
def test_ambiguous_mount(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, mounts: list[tuple[int, str]]
) -> None:
    """Refuse a repeated or missing mount even when its type is supported."""
    _publish(monkeypatch, mounts)
    assert not is_local(tmp_path), "Ambiguous mount accepted"
