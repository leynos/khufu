"""Check the installed metadata commands from outside the source checkout.

Build a wheel and run tests.protocol_wheel with isolated imports and settings.
Exercise khufu.console and verify that the path from khufu.skills.workflow
still exposes both consumer smoke examples after the command exits.
"""

import asyncio
import contextlib
import hashlib
import sys
import tempfile
import typing as typ
from pathlib import Path
from types import SimpleNamespace

import pytest

from tests import protocol_wheel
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
        print("Installed wheel SHA-256", hashlib.sha256(wheel.read_bytes()).hexdigest())
        venv = Path(directory) / ".venv"
        monkeypatch.setenv("UV_PROJECT_ENVIRONMENT", str(venv))
        sync = uv("sync", "--locked", "--no-build", "--no-dev", "--no-install-project")
        _require_success(sync, ROOT)
        python = venv / "bin/python"
        install = uv("pip", "install", "--no-deps", "--python", str(python), str(wheel))
        _require_success(install, ROOT)
        for variable in ("PYTHONHOME", "PYTHONPATH"):
            monkeypatch.delenv(variable, raising=False)
        yield python


@pytest.mark.timeout(90)
def test_installed_context(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Run the isolated protocol probe from a directory without source imports."""
    with installed_python(monkeypatch) as python:
        monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
        probe = _builder(str(python))("-I", str(ROOT / "tests/protocol_wheel.py"))
        _require_success(probe, tmp_path)

        monkeypatch.chdir(tmp_path)
        runtime = SimpleNamespace(
            path=sys.path, prefix=str(python.parents[1]), executable=str(python)
        )
        monkeypatch.setattr(protocol_wheel, "sys", runtime)
        _check_installed_controls(tmp_path, python.parents[1])


def _check_installed_controls(root: Path, prefix: Path) -> None:
    """Reject redirected and altered files, then recheck the restored wheel."""
    assert asyncio.run(protocol_wheel._context()), (
        "Installed command metadata disagrees"
    )
    result = asyncio.run(protocol_wheel._result("skill-path"))
    skill = Path(result["path"])
    assert skill.resolve().is_relative_to(prefix), "Unsafe path"
    original = skill.read_bytes()
    outside = root / "SKILL.md"
    outside.write_bytes(original)
    assert not protocol_wheel._check_skill(outside), "Accepted an external copy"
    try:
        skill.write_bytes(original + b"\n")
        assert not asyncio.run(protocol_wheel._context()), (
            "Accepted altered skill bytes"
        )
    finally:
        skill.write_bytes(original)
    assert protocol_wheel._check_skill(skill), "Restoration lost workflow bindings"
    with pytest.raises(RuntimeError, match="Installed invocation failed"):
        asyncio.run(protocol_wheel._result("agent-context", "--command", "unknown"))
