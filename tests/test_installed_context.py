"""Qualify installed metadata commands and consumer bindings without a checkout."""

import contextlib
import hashlib
import tempfile
import typing as typ
from pathlib import Path

import pytest

from khufu.adapters import candidate
from khufu.domain.workspace import Toolchain
from khufu.schemas.workspace import WorkspaceError
from tests.test_package_boundaries import ROOT, _builder, _require_success

if typ.TYPE_CHECKING:
    import collections.abc as cabc


@contextlib.contextmanager
def installed_python(monkeypatch: pytest.MonkeyPatch) -> cabc.Generator[Path]:
    """Build and install an independent wheel with locked runtime dependencies.

    Yields
    ------
    Path
        The isolated interpreter for the lifetime of the test.
    """
    build = ROOT / "build"
    build.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=build) as directory:
        uv = _builder("uv")
        _require_success(uv("build", "--wheel", "--out-dir", directory), ROOT)
        (wheel,) = Path(directory).glob("*.whl")
        venv = Path(directory) / ".venv"
        monkeypatch.setenv("UV_PROJECT_ENVIRONMENT", str(venv))
        sync = uv("sync", "--locked", "--no-build", "--no-dev", "--no-install-project")
        _require_success(sync, ROOT)
        python = venv / "bin/python"
        install = uv("pip", "install", "--no-deps", "--python", str(python), str(wheel))
        _require_success(install, ROOT)
        monkeypatch.delenv("PYTHONPATH", raising=False)
        yield python


@pytest.mark.timeout(90)
def test_installed_context(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Run the isolated protocol probe from a directory without source imports."""
    with installed_python(monkeypatch) as python:
        monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
        probe = _builder(str(python))("-I", str(ROOT / "tests/protocol_wheel.py"))
        _require_success(probe, tmp_path)
        _verify_candidate(python, monkeypatch)


def _verify_candidate(python: Path, patch: pytest.MonkeyPatch) -> None:
    """Bind the wheel to its own installation and detect changed package bytes."""
    site = python.parents[1] / "lib/python3.14/site-packages"
    (wheel,) = python.parents[2].glob("*.whl")
    lock = ROOT / "uv.lock"
    patch.setenv("KHUFU_CANDIDATE_WHEEL", str(wheel))
    patch.setenv("KHUFU_CANDIDATE_RELEASE_LOCK", str(lock))
    patch.syspath_prepend(str(site))
    _assert_invalid_candidate()
    patch.setattr(candidate, "__file__", str(site / "khufu/adapters/candidate.py"))
    expected = Toolchain(
        "khufu-cli",
        wheel.name.split("-")[1],
        hashlib.sha256(wheel.read_bytes()).hexdigest(),
        hashlib.sha256(lock.read_bytes()).hexdigest(),
    )
    assert candidate.selection() == expected, "Wrong wheel or lock identity"
    member = site / "khufu/__init__.py"
    member.unlink()
    member.write_bytes(b"changed")
    _assert_invalid_candidate()


def _assert_invalid_candidate() -> None:
    """Require the same refusal for a foreign origin or changed content."""
    with pytest.raises(WorkspaceError) as error:
        candidate.selection()
    assert error.value.failure.code == "INVALID_CANDIDATE", "Wrong refusal"
