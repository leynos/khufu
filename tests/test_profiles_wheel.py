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


async def _run(command: cuprum.SafeCmd, cwd: Path, expected: int = 0) -> dict:
    """Require one undecorated envelope from a bounded process.

    Returns
    -------
    dict
        Parsed result or fixed diagnostic.
    """
    context = cuprum.ExecutionContext(cwd=cwd)
    result = await asyncio.wait_for(command.run(context=context), timeout=10)
    assert result.exit_code == expected, "Wrong installed exit"
    response, other = (
        (result.stderr, result.stdout) if expected else (result.stdout, result.stderr)
    )
    assert not other, "Installed streams mixed"
    text = response or ""
    assert text.count("\n") == 1, "Extra output or prompt"
    assert "\x1b" not in text, "ANSI in machine output"
    assert str(cwd) not in text, "Private path disclosed"
    return json.loads(text)["error" if expected else "result"]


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
    context = asyncio.run(_run(cli("agent-context", "--detail", "--limit", "200"), cwd))
    assert context["profiles"] == expected, "Context included private settings"
    _check_metadata(context)
    profile("delete", "episodic")
    assert profile("list")["items"] == ["ghillie"], "Incorrect removal"
    assert profile("get") == defaults, "Defaults changed"


def _check_metadata(context: dict) -> None:
    """Check profile metadata in the installed, paged command index."""
    assert context["response_schema"], "Missing response contract"
    schemas = {item["name"]: item["request_schema"] for item in context["commands"]}
    for name in ("plan create", "run create"):
        selector = schemas[name]["properties"]["profile"]
        assert selector == {"type": "string", "x-cli-flag": "--profile"}, (
            "Lost selector"
        )
        assert "profile" not in schemas[name]["required"], "Mandatory selector"
    for name in ("profile create", "profile update", "profile get"):
        settings = schemas[name]["properties"]
        assert settings["delivery"]["enum"] == ["stdout", "file"], "Lost delivery"
        assert settings["cpu"]["type"] == "integer", "Wrong budget type"
    for name in ("agent-context", "profile list"):
        controls = schemas[name]["properties"]
        assert controls["limit"]["type"] == "integer", "Missing limit"
        assert controls["cursor"]["type"] == "string", "Missing cursor"


def _failures(binary: Path, cwd: Path) -> None:
    """Require the installed failure taxonomy on stderr with empty stdout."""
    cli = _builder(str(binary))
    for args, status, code in (
        (("get", "--cpu", "0"), 2, "INVALID_PROFILE"),
        (("get", "episodic"), 4, "PROFILE_MISSING"),
        (("create", "ghillie"), 5, "PROFILE_EXISTS"),
    ):
        error = asyncio.run(_run(cli("profile", *args, "--json"), cwd, status))
        assert error["code"] == code, "Wrong installed error"
        assert error["received"] is None, "Reflected input"
    path = cwd / "config/khufu/profiles.json"
    path.chmod(0o644)
    unsafe = asyncio.run(_run(cli("profile", "list"), cwd, 6))
    assert unsafe["code"] == "PROFILE_STORAGE", "Unsafe storage accepted"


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
        binary = venv / "bin/khufu"
        _probe(binary, tmp_path, monkeypatch)
        _failures(binary, tmp_path)
