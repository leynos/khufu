"""Exercise metadata commands through khufu.console before installation.

Check that khufu.cli.protocol routes success and failure to separate streams.
Verify selector errors and missing khufu.skills.workflow resources without
executing operations that this build does not provide.
"""

import builtins
import errno
import functools
import io
import json
import os
import socket
import sys
import time
import typing as typ
from unittest import mock

import pytest

from khufu import console
from khufu.application.workspace import Discovery
from khufu.cli.protocol import Invocation, invoke
from khufu.cli.registry import build_app, parse_request
from khufu.schemas.bounds import Page
from khufu.schemas.envelope import Failure, Success
from khufu.skills import workflow

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from pathlib import Path


def _invoke(
    capsys: pytest.CaptureFixture[str],
    expected: int,
    *args: str,
    main: cabc.Callable[[], int] = console.main,
) -> str:
    """Require the expected exit and a single output channel.

    Returns
    -------
    str
        The complete response on the expected stream.
    """
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(sys, "argv", ["khufu", *args])
        assert main() == expected, "Unexpected console exit"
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


@pytest.mark.parametrize("directory", [True, False])
def test_missing_resource(
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
    *,
    directory: bool,
) -> None:
    """A missing packaged file yields a stable failure without a filesystem path."""
    if directory:
        (tmp_path / "SKILL.md").mkdir()
    locator = functools.partial(workflow.require_skill, tmp_path / "SKILL.md")
    err = _invoke(
        capsys, 4, "skill-path", main=functools.partial(console.main, locator=locator)
    )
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


@pytest.mark.parametrize("loop", [True, False], ids=["symlink-loop", "permission"])
def test_private_skill_fault(
    capsys: pytest.CaptureFixture[str],
    caplog: pytest.LogCaptureFixture,
    tmp_path: Path,
    *,
    loop: bool,
) -> None:
    """Compare unconfigured console output with an explicitly observed dispatch."""
    skill = tmp_path / "SKILL.md"
    if loop:
        skill.symlink_to(skill)
        with pytest.raises(OSError, check=lambda error: error.errno == errno.ELOOP):
            skill.stat()
        lookup = mock.Mock(wraps=functools.partial(workflow.require_skill, skill))
    else:
        lookup = mock.Mock(side_effect=PermissionError(errno.EACCES, str(skill)))
    public = _invoke(
        capsys,
        70,
        "skill-path",
        "--json",
        main=functools.partial(console.main, locator=lookup),
    )
    lookup.assert_called_once_with()
    assert public.count("\n") == 1, "Additional diagnostics"
    assert str(tmp_path) not in public, "Leaked filesystem error"
    error = json.loads(public)["error"]
    assert (error["code"], error["message"]) == (
        "INTERNAL_ERROR",
        "Could not produce a response.",
    ), "Filesystem failures require the fixed internal error"
    reporter = mock.Mock()
    factory = mock.Mock(return_value="req_skill")
    binding = Invocation(
        functools.partial(console.dispatch, locator=lookup),
        report_error=reporter,
        request_id_factory=factory,
    )
    out, err = io.StringIO(), io.StringIO()
    status = invoke(["skill-path", "--json"], binding, stdout=out, stderr=err)
    assert lookup.call_args_list == [mock.call(), mock.call()], "Observer missed lookup"
    factory.assert_called_once_with()
    reporter.assert_called_once_with(
        "INTERNAL_ERROR", "skill-path", "operation", "req_skill"
    )
    assert status == 70, "Observer changed status"
    assert not out.getvalue(), "Partial response"
    assert err.getvalue() == public, "Observer changed the public diagnostic"
    assert not caplog.records, "Private failure reached a standard logging handler"


@pytest.mark.parametrize("command", ["agent-context", "skill-path"])
def test_read_only_inspection(command: str) -> None:
    """Reject file writes, network access and clock reads during query dispatch."""
    request = parse_request(build_app(), [command])
    lookup = mock.Mock(wraps=workflow.skill_path)
    forbidden = mock.Mock(side_effect=AssertionError("Inspection attempted an effect"))
    with pytest.MonkeyPatch.context() as guard:
        for module, names in (
            (builtins, ("open",)),
            (io, ("open",)),
            (os, ("open", "write", "mkdir", "remove", "unlink", "rename", "replace")),
            (socket, ("socket", "getaddrinfo", "create_connection")),
            (time, ("time", "time_ns", "monotonic", "monotonic_ns", "perf_counter")),
        ):
            for name in names:
                guard.setattr(module, name, forbidden)
        outcome = console.dispatch(
            request, locator=lookup, discovery=Discovery(lambda: None, forbidden)
        )
    forbidden.assert_not_called()
    if command == "agent-context":
        lookup.assert_not_called()
        assert isinstance(outcome, Page), "Wrong response"
        assert outcome.records, "Missing index"
    else:
        lookup.assert_called_once_with()
        assert isinstance(outcome, Success), "Missing skill"
        assert outcome.result["path"] == str(workflow.skill_path()), "Unexpected path"


def test_unconfigured_context(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Without workspace configuration the generated index must remain identical."""
    from khufu.cli.agent_context import agent_context

    monkeypatch.chdir(tmp_path)
    for key in (
        "KHUFU_WORKSPACE",
        "KHUFU_CANDIDATE_WHEEL",
        "KHUFU_CANDIDATE_RELEASE_LOCK",
    ):
        monkeypatch.delenv(key, raising=False)
    args = ["agent-context", "--limit", "200"]
    expected = agent_context(parse_request(build_app(), args))
    result = json.loads(_invoke(capsys, 0, *args))
    assert not result["truncated"], "Default index lost records"
    assert result["result"] == expected, "Ambient settings changed the index"


@pytest.mark.parametrize(
    "argv", [["agent-context"], ["app", "list"], ["app", "get", "episodic"]]
)
def test_unwired_discovery(argv: list[str]) -> None:
    """Missing dependencies cannot certify an empty workspace."""
    result = console.dispatch(parse_request(build_app(), argv))
    assert isinstance(result, Failure), "Unconfigured discovery was accepted"
    assert result.code == "COMMAND_UNAVAILABLE", (
        "Unconfigured discovery looked configured"
    )
