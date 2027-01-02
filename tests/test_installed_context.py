"""Check the console and candidate adapter against an isolated wheel.

Install the locked runtime outside the source import path and compare discovery
with pinned consumer facts. Controlled changes to installed files test that
the workspace selection cannot attest a different package. The protocol_wheel probe
also checks installed skill containment and both consumer smoke examples.
"""

import asyncio
import contextlib
import hashlib
import json
import sys
import tempfile
import typing as typ
from pathlib import Path
from types import SimpleNamespace

import cuprum
import pytest

from khufu.adapters import candidate
from khufu.domain.workspace import Toolchain
from khufu.schemas.workspace import WorkspaceError
from tests import protocol_wheel
from tests.discovery_state import (
    VIOLATION,
    checkout_state,
    expected_contract,
    use_local_workspace,
)
from tests.test_contract_discovery import _checkout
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
        yield python


@pytest.mark.timeout(90)
def test_installed_context(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Run the isolated protocol probe from a directory without source imports."""
    with installed_python(monkeypatch) as python:
        use_local_workspace(monkeypatch, tmp_path)
        probe = _builder(str(python))("-I", str(ROOT / "tests/protocol_wheel.py"))
        _require_success(probe, tmp_path)

        runtime = SimpleNamespace(
            path=sys.path, prefix=str(python.parents[1]), executable=str(python)
        )
        monkeypatch.setattr(protocol_wheel, "sys", runtime)
        _check_installed_controls(tmp_path, python.parents[1])
        _verify_candidate(python, monkeypatch, tmp_path)


def _check_installed_controls(root: Path, prefix: Path) -> None:
    """Reject redirected and altered files, then recheck the restored wheel."""
    _check_commands("agent-context", "--command", "unknown")
    result = asyncio.run(protocol_wheel._result("skill-path"))
    skill = Path(result["path"])
    assert skill.resolve().is_relative_to(prefix), "Unsafe path"
    original = skill.read_bytes()
    outside = root / "SKILL.md"
    outside.write_bytes(original)
    assert not protocol_wheel._check_skill(outside), "Accepted an external copy"
    skill.unlink()
    try:
        skill.write_bytes(original + b"\n")
        assert not asyncio.run(protocol_wheel._context()), (
            "Accepted altered skill bytes"
        )
    finally:
        skill.write_bytes(original)
    assert protocol_wheel._check_skill(skill), "Restoration lost workflow bindings"


def _check_commands(*invalid: str) -> None:
    """Check discovery and an invalid selector in the same installation."""
    assert asyncio.run(protocol_wheel._context()), "Invalid installed context"
    with pytest.raises(RuntimeError, match="Installed invocation failed"):
        asyncio.run(protocol_wheel._result(*invalid))


def _verify_candidate(python: Path, patch: pytest.MonkeyPatch, root: Path) -> None:
    """Bind the wheel to its own installation and detect changed package bytes."""
    site = python.parents[1] / "lib/python3.14/site-packages"
    (wheel,) = python.parents[2].glob("*.whl")
    lock = ROOT / "uv.lock"
    environment = {
        "KHUFU_CANDIDATE_WHEEL": str(wheel),
        "KHUFU_CANDIDATE_RELEASE_LOCK": str(lock),
    }
    patch.syspath_prepend(str(site))
    _assert_invalid_candidate(environment)
    patch.setattr(candidate, "__file__", str(site / "khufu/adapters/candidate.py"))
    expected = Toolchain(
        "khufu-cli",
        wheel.name.split("-")[1],
        hashlib.sha256(wheel.read_bytes()).hexdigest(),
        hashlib.sha256(lock.read_bytes()).hexdigest(),
    )
    assert candidate.selection(environment) == expected, "Wrong wheel or lock identity"
    for key, value in environment.items():
        patch.setenv(key, value)
    _check_apps(python, root, expected)
    _tamper_installation(site, environment, expected)


def _tamper_installation(
    site: Path, environment: dict[str, str], expected: Toolchain
) -> None:
    """Change one installed member at a time without writing through hard links."""
    info = site / f"khufu_cli-{expected.version}.dist-info"
    for member in (site / "khufu/__init__.py", info / "METADATA", info / "WHEEL"):
        original = member.read_bytes()
        member.unlink()
        try:
            member.write_bytes(original + b"\n")
            _assert_invalid_candidate(environment)
        finally:
            member.write_bytes(original)
        assert candidate.selection(environment) == expected, "Failed to restore member"


def _assert_invalid_candidate(environment: dict[str, str]) -> None:
    """Require the same refusal for a foreign origin or changed content."""
    with pytest.raises(WorkspaceError) as error:
        candidate.selection(environment)
    assert error.value.failure.code == "INVALID_CANDIDATE", "Wrong refusal"


def _check_apps(python: Path, root: Path, pin: Toolchain) -> None:
    """Probe the isolated installed CLI with trapped consumer checkouts."""
    for name in ("episodic", "ghillie"):
        checkout = _checkout(root / name, name)
        (checkout / f"{name}.py").write_text(
            "raise AssertionError('consumer import')", encoding="utf-8"
        )
        hook = checkout / "hook"
        hook.write_text("#!/bin/sh\nexit 1\n", encoding="utf-8")
        hook.chmod(0o700)
    (root / "khufu.workspace.toml").write_text(
        f"""schema_version = 1
[applications]
episodic = "episodic"
ghillie = "ghillie"
[toolchain]
distribution = "khufu-cli"
version = "{pin.version}"
wheel_sha256 = "{pin.wheel_sha256}"
release_lock_sha256 = "{pin.release_lock_sha256}"
""",
        encoding="utf-8",
    )
    _check_installed_context(root)
    _forbidden_read(python, root)
    before = checkout_state(root)
    items = _query(python, root, "app", "list")["result"]["items"]
    assert [row["application"] for row in items] == ["episodic", "ghillie"], "Wrong IDs"
    for row in items:
        name = row["application"]
        result = _query(python, root, "app", "get", name)["result"]
        assert result == expected_contract(name), "Incomplete installed contract"
        context = _query(
            python, root, "agent-context", "--application", name, "--limit", "60"
        )
        assert context["result"]["application_contracts"] == [result], "Wrong details"
    assert checkout_state(root) == before, "Discovery modified a checkout"
    target = root / "ghillie/Dockerfile"
    target.unlink()
    target.symlink_to(root / "episodic/Dockerfile")
    error = _query(python, root, "app", "list", status=2)["error"]
    assert error["field"] == "/image/dockerfile", "Escape accepted"
    safe = _query(python, root, "app", "get", "episodic")["result"]
    assert safe["functional"] == ["series-profile-create-read"], "Read broken sibling"


_PROBE = str(ROOT / "tests/discovery_state.py")


def _query(python: Path, root: Path, *args: str, status: int = 0) -> dict[str, typ.Any]:
    """Run installed discovery outside the source checkout.

    Returns
    -------
    dict
        A single bounded response.
    """
    return _run_probe(python, root, (_PROBE, *args), status)


def _run_probe(
    python: Path, root: Path, args: tuple[str, ...], status: int
) -> dict[str, typ.Any]:
    """Verify channels, framing and size for ordinary and faulted probes.

    Returns
    -------
    dict
        The decoded envelope.
    """
    probe = _builder(str(python))("-IB", *args)
    result = probe.run_sync(
        context=cuprum.ExecutionContext(cwd=root), capture=True, echo=False
    )
    assert result.exit_code == status, "Unexpected installed status"
    text, other = (
        (result.stderr, result.stdout) if status else (result.stdout, result.stderr)
    )
    assert not other, "Unexpected output channel"
    assert text, "Empty document"
    assert text.count("\n") == 1, "Invalid response framing"
    assert len(text.encode()) <= 65536, "Oversized installed response"
    assert "\x1b" not in text, "Unexpected decoration"
    return json.loads(text)


def _forbidden_read(python: Path, root: Path) -> None:
    """Prove that a sibling read fails the probe, even if its error is hidden."""
    inject = """
import contextlib, runpy, sys
from pathlib import Path
from khufu.application import workspace

inspect = workspace.inspect_workspace
def read_both(*args, **kwargs):
    with {scope}:
        {path}.read_bytes()
    return inspect(*args, **kwargs)

workspace.inspect_workspace = read_both
sys.argv = sys.argv[1:]
runpy.run_path(sys.argv[0], run_name="__main__")
"""
    relative = "Path('ghillie/.khufu.toml')"
    exposed, hidden = "contextlib.nullcontext()", "contextlib.suppress(Exception)"
    command = (_PROBE, "app", "get", "episodic")
    for path in (relative + ".resolve()", relative):
        script = inject.format(scope=exposed, path=path)
        record = _run_probe(python, root, ("-c", script, *command), VIOLATION)
        assert record["error"]["code"] == "INTERNAL_ERROR", "Missed access"
        assert "ghillie" not in json.dumps(record), "Sibling path disclosed"
    script = inject.format(scope=hidden, path=relative)
    result = _builder(str(python))("-IB", "-c", script, *command).run_sync(
        context=cuprum.ExecutionContext(cwd=root), capture=True, echo=False
    )
    assert result.stdout, "Injection did not hide the error"
    assert json.loads(result.stdout)["result"], "Hidden access changed the response"
    assert result.exit_code == VIOLATION, "Hidden access passed the probe"


def _check_installed_context(root: Path) -> None:
    """Verify installed entry points against the mapped inventory on closed pipes."""
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv("KHUFU_WORKSPACE", str(root / "khufu.workspace.toml"))
        patch.chdir(root)
        _check_commands("app", "get", "unknown")
        selected = asyncio.run(
            protocol_wheel._result(
                "agent-context", "--application", "ghillie", "--limit", "60"
            )
        )
        expected = asyncio.run(protocol_wheel._result("app", "get", "ghillie"))
        assert selected["application_contracts"] == [expected], "Invalid selection"
