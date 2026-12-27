"""Exercise metadata commands through khufu.console before installation.

Check that khufu.cli.protocol routes success and failure to separate streams.
Verify selector errors and missing khufu.skills.workflow resources without
executing operations that this build does not provide.
"""

import json
import sys
import typing as typ

import pytest

from khufu import console

if typ.TYPE_CHECKING:
    from pathlib import Path


@pytest.fixture(autouse=True)
def isolate_profiles(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Read only the test inventory when inspecting installed commands."""
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))


def _invoke(capsys: pytest.CaptureFixture[str], expected: int, *args: str) -> str:
    """Require the expected exit and a single output channel.

    Returns
    -------
    str
        The complete response on the expected stream.
    """
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(sys, "argv", ["khufu", *args])
        assert console.main() == expected, "Unexpected console exit"
    out, err = capsys.readouterr()
    if expected:
        assert not out, "Failure produced stdout"
        return err
    assert not err, "Unexpected diagnostics"
    return out


@pytest.mark.parametrize("detail", [(), ("--detail",)])
@pytest.mark.parametrize("selector", [(), ("--command", "plan create")])
def test_console_index(
    capsys: pytest.CaptureFixture[str],
    detail: tuple[str, ...],
    selector: tuple[str, ...],
) -> None:
    """Parse exactly one document from the normal non-terminal entry point."""
    out = _invoke(capsys, 0, "agent-context", *selector, *detail)
    assert len(out.encode()) <= 65536, "Oversized index"
    assert "\x1b" not in out, "Unexpected decoration"
    record = json.loads(out)
    assert record["command"] == "agent-context", "Wrong operation"
    commands = record["result"]["commands"]
    assert commands, "Empty index"
    if selector:
        names = [item["name"] for item in commands]
        assert names == ["plan create"], "Unrelated contracts"
    assert ("examples" in commands[0]) == bool(detail or selector), "Wrong expansion"


@pytest.mark.parametrize("detail", [(), ("--detail",)])
@pytest.mark.parametrize(
    "flags",
    [
        ("--command",),
        ("--application",),
        ("--command", "plan create", "--application"),
        ("--application", "ghillie", "--command"),
    ],
)
@pytest.mark.parametrize(
    "value",
    ["", "unknown", "\x1b[2Jhostile", "界" * 22000],
    ids=["empty", "absent", "control", "oversized"],
)
def test_console_invalid(
    capsys: pytest.CaptureFixture[str],
    detail: tuple[str, ...],
    flags: tuple[str, ...],
    value: str,
) -> None:
    """Reject malformed selections without exposing the original input."""
    err = _invoke(capsys, 2, "agent-context", *detail, *flags, value)
    _assert_selection_error(err)


def _assert_selection_error(err: str) -> None:
    """Require one bounded, fixed diagnostic for every rejected selector."""
    assert len(err.encode()) < 1024, "Oversized error"
    assert "\x1b" not in err, "Terminal control"
    error = json.loads(err)["error"]
    assert error["code"] == "INVALID_SELECTION", "Wrong classification"
    assert error["message"] == "Unknown command or application.", "Reflected selectors"
    assert error["received"] is None, "Leaked selection"


def test_unimplemented(capsys: pytest.CaptureFixture[str]) -> None:
    """A parsed operation without a handler cannot announce success."""
    err = _invoke(capsys, 4, "doctor")
    assert json.loads(err)["error"]["code"] == "COMMAND_UNAVAILABLE", "Wrong failure"


def test_missing_resource(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    """A missing packaged file yields a stable failure without a filesystem path."""
    monkeypatch.setattr(console.workflow, "__file__", str(tmp_path / "workflow.py"))
    err = _invoke(capsys, 4, "skill-path")
    assert str(tmp_path) not in err, "Private directory exposed"
    assert json.loads(err)["error"]["code"] == "SKILL_UNAVAILABLE", "Wrong failure"


@pytest.mark.parametrize("detail", [(), ("--detail",)])
@pytest.mark.parametrize(
    "command",
    ["plan create", "", "unknown", "\x1bhostile", "界" * 22000],
    ids=["known", "empty", "absent", "control", "oversized"],
)
@pytest.mark.parametrize(
    "application",
    ["", "unknown", "\x1bhostile", "界" * 22000],
    ids=["empty", "absent", "control", "oversized"],
)
def test_both_selectors(
    capsys: pytest.CaptureFixture[str],
    detail: tuple[str, ...],
    command: str,
    application: str,
) -> None:
    """Even hostile values in both selectors yield one fixed error."""
    err = _invoke(
        capsys,
        2,
        "agent-context",
        "--command",
        command,
        "--application",
        application,
        *detail,
    )
    _assert_selection_error(err)


def test_skill_location(capsys: pytest.CaptureFixture[str]) -> None:
    """Resolve the actual skill using the successful console path."""
    out = _invoke(capsys, 0, "skill-path")
    path = console.workflow.skill_path()
    assert json.loads(out)["result"]["path"] == str(path), "Unexpected resource"
    assert path.is_file(), "Missing skill"
    assert path.name == "SKILL.md", "Wrong file"
