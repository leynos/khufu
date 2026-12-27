"""Install a locked wheel and exercise persistent profiles outside the checkout."""

import asyncio
import hashlib
import json
import os
import tempfile
from pathlib import Path

import cuprum
import pytest

from tests.test_package_boundaries import ROOT, _builder, _require_success


async def _run(command: cuprum.SafeCmd, cwd: Path) -> dict:
    """Require one undecorated success envelope from a bounded process.

    Returns
    -------
    dict
        Parsed result payload.
    """
    context = cuprum.ExecutionContext(cwd=cwd)
    result = await asyncio.wait_for(command.run(context=context), timeout=10)
    assert result.exit_code == 0, "Installed operation failed"
    assert not result.stderr, "Unexpected installed diagnostic"
    text = result.stdout or ""
    assert text.count("\n") == 1, "Extra output or prompt"
    assert "\x1b" not in text, "ANSI in machine output"
    return json.loads(text)["result"]


def _probe(binary: Path, cwd: Path, patch: pytest.MonkeyPatch) -> None:
    """Verify all five commands in fresh processes with private host state."""
    for key in tuple(os.environ):
        if key.startswith("KHUFU_") or key == "PYTHONPATH":
            patch.delenv(key)
    patch.setenv("HOME", str(cwd))
    patch.setenv("XDG_CONFIG_HOME", str(cwd / "config"))
    cli = _builder(str(binary))

    def profile(*args: str) -> dict:
        """Run an explicit JSON request from outside the checkout.

        Returns
        -------
        dict
            The installed console payload.
        """
        return asyncio.run(_run(cli("profile", *args, "--json"), cwd))

    defaults = profile("get")
    assert defaults["profile"] is None, "Implicit selection"
    assert defaults["settings"]["delivery"]["source"] == "defaults", "Wrong default"
    profile("create", "episodic", "--cpu", "2")
    assert profile("get") == defaults, "Stored profile selected implicitly"
    patch.setenv("KHUFU_CPU", "3")
    winner = profile("get", "episodic", "--cpu", "4")["settings"]["cpu"]
    assert winner == {"value": 4, "source": "flags"}, "Explicit override lost"
    patch.delenv("KHUFU_CPU")
    profile("update", "episodic", "--cpu", "5")
    stored = profile("get", "episodic")["settings"]["cpu"]
    assert stored == {"value": 5, "source": "profile"}, "Patch did not persist"
    profile("create", "ghillie", "--delivery", "file")
    expected = ["episodic", "ghillie"]
    assert profile("list")["items"] == expected, "Wrong names"
    context = asyncio.run(_run(cli("agent-context"), cwd))
    assert context["profiles"] == expected, "Context included private settings"
    profile("delete", "episodic")
    assert profile("list")["items"] == ["ghillie"], "Incorrect removal"
    assert profile("get") == defaults, "Defaults changed"


@pytest.mark.timeout(90)
def test_installed_profiles(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Build and install an independent wheel with locked runtime dependencies."""
    build = ROOT / "build"
    build.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=build) as directory:
        uv = _builder("uv")
        _require_success(uv("build", "--wheel", "--out-dir", directory), ROOT)
        (wheel,) = Path(directory).glob("*.whl")
        print("Profile wheel SHA-256", hashlib.sha256(wheel.read_bytes()).hexdigest())
        venv = Path(directory) / ".venv"
        monkeypatch.setenv("UV_PROJECT_ENVIRONMENT", str(venv))
        sync = uv("sync", "--locked", "--no-build", "--no-dev", "--no-install-project")
        _require_success(sync, ROOT)
        python = venv / "bin/python"
        install = uv("pip", "install", "--no-deps", "--python", str(python), str(wheel))
        _require_success(install, ROOT)
        _probe(venv / "bin/khufu", tmp_path, monkeypatch)
