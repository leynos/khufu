"""Exercise release steps without contacting GitHub or publishing."""

import json
import sys
from pathlib import Path

import pytest
import yaml

# Pytest imports this module-level hook to provide the isolated runner.
__all__ = ("pytest_plugins",)

pytest_plugins = ("pytester",)
_WORKFLOW = Path(__file__).resolve().parents[1] / ".github/workflows/release.yml"
_WHEEL = "khufu_cli-1.2.3-py3-none-any.whl"


@pytest.mark.parametrize(
    "case",
    [
        ("v1.2.3", "1.2.3", True),
        ("v1.2.3rc4", "1.2.3rc4", True),
        ("1.2.3", "1.2.3", False),
        ("v1.2.3", "1.2.4", False),
        ("v1.2.3rc", "1.2.3rc", False),
        ("v1.2.3a1", "1.2.3a1", False),
        ("v1.2.3\n", "1.2.3\n", False),
        ("v1.2.3", None, False),
    ],
)
def test_tag(
    pytester: pytest.Pytester,
    monkeypatch: pytest.MonkeyPatch,
    case: tuple[str, str | None, bool],
) -> None:
    """The build never starts on a malformed or mismatched release tag."""
    tag, version, accepted = case
    jobs = yaml.safe_load(_WORKFLOW.read_text(encoding="utf-8"))["jobs"]
    guard, build = jobs["pure-wheel"]["steps"][-2:]
    assert guard.get("shell") == "python", "No version check before build"
    assert build["uses"] == "./.github/actions/pure-python-wheel", "Build bypassed"
    assert jobs["release"]["needs"] == ["pure-wheel"], "Draft bypasses build"
    if version is not None:
        (pytester.path / "pyproject.toml").write_text(
            f"[project]\nversion = {json.dumps(version)}\n", encoding="utf-8"
        )
    monkeypatch.setenv("GITHUB_REF_NAME", tag)
    result = pytester.run(sys.executable, "-I", "-c", guard["run"])
    assert (result.ret == 0) is accepted, "Unexpected version decision"


@pytest.mark.parametrize(
    ("files", "exit_code"),
    [
        ([_WHEEL], 0),
        ([_WHEEL], 7),
        ([], None),
        ([_WHEEL, "other.whl"], None),
        (["khufu_cli-1.2.4-py3-none-any.whl"], None),
        (["another-1.2.3-py3-none-any.whl"], None),
    ],
)
def test_draft(
    pytester: pytest.Pytester,
    monkeypatch: pytest.MonkeyPatch,
    files: list[str],
    exit_code: int | None,
) -> None:
    """A missing or ambiguous asset cannot reach the recording release client."""
    workflow = yaml.safe_load(_WORKFLOW.read_text(encoding="utf-8"))
    job = workflow["jobs"]["release"]
    assert workflow["permissions"] == {"contents": "read"}, "Build has write access"
    assert job["permissions"] == {"contents": "write"}, "Missing draft permission"
    download, create = job["steps"][-2:]
    assert download["with"]["name"] == "wheels-pure", "Unexpected artefact"
    directory = pytester.path / download["with"]["path"]
    directory.mkdir()
    for name in files:
        (directory / name).touch()
    monkeypatch.setenv("GITHUB_REF_NAME", "v1.2.3")
    monkeypatch.setenv("PATH", str(pytester.path))
    recorder = pytester.path / "gh"
    recorder.write_text(
        f'#!/bin/bash\nprintf "%s\\n" "$@" >> calls\nexit {exit_code or 0}\n',
        encoding="utf-8",
    )
    recorder.chmod(0o700)
    result = pytester.run("/bin/bash", "-eo", "pipefail", "-c", create["run"])
    calls = pytester.path / "calls"
    if exit_code is None:
        assert result.ret != 0, "Invalid release succeeded"
        assert not calls.exists(), "Invalid asset reached GitHub"
        return
    assert result.ret == exit_code, "Upload failure masked"
    args = calls.read_text(encoding="utf-8").splitlines()
    assert args[:3] == ["release", "create", "v1.2.3"], "Wrong release target"
    assert sorted(args[3:-1]) == [
        "--draft",
        "--generate-notes",
        "--verify-tag",
    ], "Unsafe release options"
    assert args[-1] == f"dist/{_WHEEL}", "Wrong wheel attached"
