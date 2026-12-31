"""Challenge the local distribution binding independently of checkout selection.

Build minimal wheels and matching recorded installations, then alter exactly one
inventory at a time. Exercise the console adapter's public selection boundary.
The installed context suite separately verifies real uv metadata and bytes.
"""

import zipfile
from importlib import metadata
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from khufu.adapters import candidate
from khufu.schemas.workspace import WorkspaceError

_ADAPTER = "khufu/adapters/candidate.py"
_INFO = "khufu_cli-0.1.0.dist-info"


def _distribution(root: Path, files: dict[str, bytes]) -> None:
    """Materialize an installed distribution with its own recorded inventory."""
    for name, content in files.items():
        member = root / name
        member.parent.mkdir(parents=True, exist_ok=True)
        member.write_bytes(content)
    record = root / _INFO / "RECORD"
    record.write_text("".join(f"{name},,\n" for name in files), encoding="utf-8")


def _archive(root: Path, files: dict[str, bytes], duplicate: str | None) -> Path:
    """Construct a wheel with an optional repeated member.

    Returns
    -------
    Path
        The selection input, including an unrelated distribution record.
    """
    wheel = root / "candidate.whl"
    with zipfile.ZipFile(wheel, "w") as archive:
        for name, content in files.items():
            archive.writestr(name, content)
        if duplicate:
            with pytest.warns(UserWarning, match="Duplicate name"):
                archive.writestr(duplicate, files[duplicate])
    return wheel


_MEMBER = st.from_regex(r"khufu/mod[a-z]{1,6}\.py", fullmatch=True)


@settings(deadline=None)
@given(st.lists(_MEMBER, min_size=1, max_size=5, unique=True))
def test_inventory(members: list[str]) -> None:
    """Ignore unrelated records but reject ambiguous or asymmetric inventories."""
    files = dict.fromkeys(members, b"")
    files.update({
        _ADAPTER: b"",
        f"{_INFO}/METADATA": b"Name: khufu-cli\nVersion: 0.1.0\n",
        f"{_INFO}/WHEEL": b"Wheel-Version: 1.0\n",
    })
    with TemporaryDirectory() as directory, pytest.MonkeyPatch.context() as patch:
        root = Path(directory)
        _distribution(root, {**files, "khufu/__pycache__/module.pyc": b"generated"})

        def distribution(name: str) -> metadata.Distribution:
            """Resolve only the controlled installation.

            Returns
            -------
            Distribution
                The example wheel's recorded metadata.
            """
            assert name == "khufu-cli", "Wrong distribution"
            return metadata.Distribution.at(root / _INFO)

        patch.setattr(candidate, "__file__", str(root / _ADAPTER))
        lock = root / "runtime.txt"
        lock.write_bytes(b"fixture")
        complete = {**files, "extra.data/notice": b"notice"}
        wheel = _archive(root, complete, None)
        environment = {
            "KHUFU_CANDIDATE_WHEEL": str(wheel),
            "KHUFU_CANDIDATE_RELEASE_LOCK": str(lock),
        }
        assert (
            candidate.selection(environment, distribution=distribution) is not None
        ), "Rejected matching package"
        missing = dict(complete)
        del missing[members[0]]
        for inventory, duplicate in (
            (missing, None),
            ({**complete, "khufu/extra.py": b""}, None),
            (complete, members[-1]),
            (complete, "extra.data/notice"),
        ):
            _archive(root, inventory, duplicate)
            with pytest.raises(WorkspaceError) as caught:
                candidate.selection(environment, distribution=distribution)
            assert caught.value.failure.code == "INVALID_CANDIDATE", (
                "Wrong inventory diagnostic"
            )


def test_special_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A non-file must be rejected before attempting to open it."""
    monkeypatch.setattr(Path, "read_bytes", pytest.fail)
    with pytest.raises(WorkspaceError) as caught:
        candidate.selection({"KHUFU_CANDIDATE_WHEEL": str(tmp_path)})
    assert caught.value.failure.code == "INVALID_CANDIDATE", "Incorrect file diagnostic"
