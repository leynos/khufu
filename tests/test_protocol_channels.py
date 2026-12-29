"""Verify terminal policy, argument routing and client interruption.

Exercise khufu.cli.protocol.invoke on simulated terminals and pipes. Check
both streams and operation calls to detect accidental dispatch, redirected
help or human output in a machine response.
"""

import io
import json
from unittest import mock

import cyclopts
import pytest
from hypothesis import example, settings
from hypothesis import given as generate
from hypothesis import strategies as st
from pytest_bdd import given, scenario, then, when

from khufu.cli.protocol import Invocation, invoke
from khufu.schemas import bounds
from khufu.schemas.envelope import Exit, Failure, Success

_EMPTY_RESULT = Success({})
_ONE_ITEM_PAGE = bounds.Page(["one"], "rev", metadata=Success({}, summary="One item"))


class Terminal(io.StringIO):
    """Provide terminal detection without requiring an interactive session."""

    def isatty(self) -> bool:
        """Report a terminal.

        Returns
        -------
        bool
            Always true.
        """
        return True


@scenario(
    "features/protocol.feature",
    "Invalid request on a terminal with an explicit machine flag",
)
def test_terminal_error() -> None:
    """Require machine output when an invalid token appears first."""


@given("stdout is a terminal and stderr is a pipe", target_fixture="streams")
def mixed_streams() -> tuple[Terminal, io.StringIO]:
    """Build mixed streams.

    Returns
    -------
    tuple[Terminal, io.StringIO]
        Terminal and pipe.
    """
    stdout, stderr = Terminal(), io.StringIO()
    assert stdout.isatty(), "Expected terminal stdout"
    assert not stderr.isatty(), "Expected piped stderr"
    return stdout, stderr


@when("an unknown option precedes the JSON flag", target_fixture="status")
def send_invalid(streams: tuple[Terminal, io.StringIO]) -> int:
    """Send an invalid request.

    Returns
    -------
    int
        Exit code.
    """
    out, err = streams
    return invoke(["doctor", "--bad", "--json"], mock.Mock(), stdout=out, stderr=err)


@then("one input error reaches stderr and stdout stays empty")
def verify_error(streams: tuple[Terminal, io.StringIO], status: int) -> None:
    """Decode the entire stream and check the shell category."""
    out, err = streams
    assert not out.getvalue(), "Unexpected result"
    assert status == 2, "Wrong exit"
    assert json.loads(err.getvalue())["status"] == "error", "Expected failure"


@pytest.mark.parametrize(
    ("argv", "expected", "outcome"),
    [
        (["doctor"], "doctor succeeded", _EMPTY_RESULT),
        (["doctor"], "One item", _ONE_ITEM_PAGE),
        (["--help"], "Commands", _EMPTY_RESULT),
        (["plan", "--help"], "plan create", _EMPTY_RESULT),
    ],
)
def test_terminal_summary(
    argv: list[str], expected: str, outcome: Success | bounds.Page
) -> None:
    """Render static summaries with no interactive prompts."""
    out, err = Terminal(), io.StringIO()
    status = invoke(argv, lambda _: outcome, stdout=out, stderr=err)
    assert not err.getvalue(), "Unexpected diagnostic"
    assert status == 0, "Command rejected"
    assert expected in out.getvalue(), "Missing summary"


@pytest.mark.parametrize(
    ("operation", "expected"),
    [
        (mock.Mock(side_effect=KeyboardInterrupt), 130),
        (
            mock.Mock(return_value=Failure(Exit.INDETERMINATE, "LOST", "Worker lost")),
            10,
        ),
    ],
)
def test_interrupted(operation: mock.Mock, expected: int) -> None:
    """Distinguish client interruption from interrupted work."""
    out = io.StringIO()
    err = Terminal()
    status = invoke(["doctor"], operation, stdout=out, stderr=err)
    operation.assert_called_once()
    assert not out.getvalue(), "Unexpected success"
    assert expected == status, "Interrupt category changed"
    assert json.loads(err.getvalue())["status"] == "error", "Not machine mode"


@pytest.mark.parametrize("machine", [True, False])
@pytest.mark.parametrize("args", [[], ["--app", "ghillie"], ["--suite=smoke"]])
def test_command_help(
    args: list[str], *, machine: bool, capfd: pytest.CaptureFixture[str]
) -> None:
    """Render the generated leaf options on the selected channel only."""
    operation = mock.Mock()
    out = Terminal()
    err = io.StringIO()
    tokens = ["plan", "create", *args, "--help"]
    if machine:
        tokens.append("--json")
    with mock.patch("builtins.input", side_effect=AssertionError("Prompt")):
        status = invoke(tokens, operation, stdout=out, stderr=err)
    operation.assert_not_called()
    assert status == 0, "Help failed"
    assert not err.getvalue(), "Help produced diagnostics"
    captured = capfd.readouterr()
    assert not captured.out, "Help escaped to stdout"
    assert not captured.err, "Help escaped to stderr"
    text = json.loads(out.getvalue())["result"]["help"] if machine else out.getvalue()
    assert "--suite" in text, "Missing generated flag"
    assert "smoke" in text, "Missing generated choices"
    assert "\x1b" not in text, "Terminal decoration escaped"


@pytest.mark.parametrize("literal", ["--help", "--json", "-h"])
@pytest.mark.parametrize("machine", [False, True])
def test_literal_identifier(literal: str, *, machine: bool) -> None:
    """Only flags before the option boundary control rendering."""
    _check_literal(literal, machine=machine)


@settings(max_examples=35, deadline=None)
@generate(st.text())
@example("--help")
@example("--json")
@example("-h")
@example("--")
def test_delimited_text(value: str) -> None:
    """Arbitrary identifiers cannot redirect output or trigger help."""
    _check_literal(value, machine=False)


def _check_literal(literal: str, *, machine: bool) -> None:
    """Require one unchanged identifier and the selected output mode."""
    operation = mock.Mock(return_value=Success({}, summary="found"))
    out, err = Terminal(), io.StringIO()
    flags = ["--json"] if machine else []
    argv = ["app", "get", *flags, "--", literal]
    assert invoke(argv, operation, stdout=out, stderr=err) == 0, "Literal rejected"
    operation.assert_called_once()
    values = operation.call_args.args[0].values
    assert values["identifier"] == literal, "Identifier changed"
    assert not err.getvalue(), "Unexpected diagnostic"
    if machine:
        assert json.loads(out.getvalue())["command"] == "app.get", "Wrong command"
    else:
        assert out.getvalue() == "found\n", "Literal changed terminal mode"


def test_binding_defect() -> None:
    """Unexpected parser failures must not blame the caller."""
    operation = mock.Mock()
    out, err = io.StringIO(), io.StringIO()
    with mock.patch(
        "khufu.cli.protocol.parse_request", side_effect=ValueError("fault")
    ):
        status = invoke(["doctor"], operation, stdout=out, stderr=err)
    operation.assert_not_called()
    assert status == 70, "Binding fault reported as invalid input"
    assert not out.getvalue(), "Unexpected result"
    assert json.loads(err.getvalue())["error"]["code"] == "INTERNAL_ERROR", (
        "Wrong error"
    )


@pytest.mark.parametrize(
    ("argv", "exit_code", "message"),
    [
        (["doctor", "--bad"], 2, "Invalid command or arguments. Check command help."),
        (["doctor"], 5, "Plan changed"),
        (["doctor"], 70, "This command cannot resume the selected collection."),
    ],
)
def test_human_error(argv: list[str], exit_code: int, message: str) -> None:
    """Terminal failures emit one plain message without a result."""
    out, err = Terminal(), io.StringIO()
    conflict = Failure(Exit.CONFLICT, "STALE", "Plan changed")
    outcome = bounds.Page(range(21), "rev") if exit_code == 70 else conflict
    status = invoke(argv, lambda _: outcome, stdout=out, stderr=err)
    assert status == exit_code, "Wrong failure classification"
    assert not out.getvalue(), "Unexpected result"
    assert err.getvalue() == message + "\n", "Wrong terminal message"


@pytest.mark.parametrize("enabled", [True, False])
def test_explicit_json_value(*, enabled: bool) -> None:
    """A boolean assignment controls machine output on a terminal."""
    out, err = Terminal(), io.StringIO()
    argv = ["doctor", f"--json={str(enabled).lower()}"]
    status = invoke(argv, lambda _: _EMPTY_RESULT, stdout=out, stderr=err)
    assert status == 0, "JSON flag rejected"
    assert not err.getvalue(), "Unexpected error"
    if enabled:
        assert json.loads(out.getvalue())["command"] == "doctor", "Human output"
    else:
        assert out.getvalue() == "doctor succeeded\n", "Machine mode forced"


@pytest.mark.parametrize("classification", list(Exit))
def test_all_channels(classification: Exit) -> None:
    """Each classified result uses exactly its designated stream."""
    out, err = io.StringIO(), io.StringIO()
    success = classification == Exit.SUCCESS
    result = Success({}) if success else Failure(classification, "BAD", "Failure")
    status = invoke(["doctor"], lambda _: result, stdout=out, stderr=err)
    assert status == int(classification), "Exit changed"
    selected, quiet = (out, err) if success else (err, out)
    assert not quiet.getvalue(), "Unexpected other stream"
    document = selected.getvalue()
    assert document.count("\n") == 1, "Extra document"
    expected = "succeeded" if success else "error"
    assert json.loads(document)["status"] == expected, "Wrong status"


@pytest.mark.parametrize("observer_fault", [None, RuntimeError("private")])
def test_observe_internal(observer_fault: Exception | None) -> None:
    """Only public command vocabulary and fixed categories reach diagnostics."""
    sink = mock.Mock(side_effect=observer_fault)
    operation = mock.Mock(side_effect=RuntimeError("private"))
    out, err = io.StringIO(), io.StringIO()
    context = Invocation(operation, lambda: "req_test", sink)
    status = invoke(["app", "get", "private"], context, stdout=out, stderr=err)
    operation.assert_called_once()
    sink.assert_called_once_with("INTERNAL_ERROR", "app.get", "operation", "req_test")
    assert status == 70, "Wrong failure status"
    assert not out.getvalue(), "Partial result"
    diagnostic = err.getvalue()
    assert diagnostic.count("\n") == 1, "Additional diagnostics"
    assert "private" not in diagnostic, "Exposed internal input"
    error = json.loads(diagnostic)["error"]
    assert error["code"] == "INTERNAL_ERROR", "Wrong code"
    assert error["message"] == "Could not produce a response.", (
        "Observer altered message"
    )


def test_one_generated_parser() -> None:
    """A caller can reuse one generated parser without leaking help state."""
    operation = mock.Mock(return_value=Success({}))
    context = Invocation(operation)
    parser = context.app
    help_out, result, err = io.StringIO(), io.StringIO(), io.StringIO()
    status = invoke(["doctor", "--help"], context, stdout=help_out, stderr=err)
    assert status == 0, "Help failed"
    assert json.loads(help_out.getvalue())["command"] == "help", "Missing help"
    operation.assert_not_called()
    assert invoke(["doctor"], context, stdout=result, stderr=err) == 0, "Request failed"
    operation.assert_called_once()
    assert json.loads(result.getvalue())["command"] == "doctor", "Help state leaked"
    assert context.app is parser, "Generated parser replaced"
    assert not err.getvalue(), "Unexpected error"


def _help_response(args: list[str], *, terminal: bool) -> tuple[int, str, str]:
    """Exercise help without permitting operation dispatch.

    Returns
    -------
    tuple[int, str, str]
        Exit status, result and diagnostics.
    """
    operation = mock.Mock()
    out, err = Terminal() if terminal else io.StringIO(), io.StringIO()
    status = invoke(["doctor", *args], operation, stdout=out, stderr=err)
    operation.assert_not_called()
    return status, out.getvalue(), err.getvalue()


@pytest.mark.parametrize("terminal", [True, False])
@pytest.mark.parametrize(
    "flag", ["--json=true", "--json=1", "--json=false", "--json=no"]
)
def test_assigned_help(flag: str, *, terminal: bool) -> None:
    """Respect boolean values on terminals and force JSON on pipes."""
    status, out, err = _help_response(["--help", flag], terminal=terminal)
    assert status == 0, "Assigned flag blocked help"
    assert not err, "Unexpected diagnostic"
    if not terminal or flag in {"--json=true", "--json=1"}:
        document = json.loads(out)
        assert document["command"] == "help", "Wrong command"
        out = document["result"]["help"]
    assert out.startswith("Usage:"), "Expected generated help"
    assert "--json" in out, "Missing generated flag"


@pytest.mark.parametrize(
    "flags",
    [
        ["--json="],
        ["--json=maybe"],
        ["--json", "--json"],
        ["--json=false", "--json=true"],
        ["--json=true", "--no-input=bad"],
        ["--json=true", "--no-input", "--no-input"],
    ],
)
def test_invalid_help_flags(flags: list[str]) -> None:
    """Invalid assignments and repeated controls must not bypass validation."""
    status, out, err = _help_response([*flags, "--help"], terminal=True)
    assert status == 2, "Bad help request accepted"
    assert not out, "Help leaked on failure"
    assert json.loads(err)["error"]["code"] == "INVALID_ARGUMENTS", "Wrong failure"


def _check_controls(flags: list[str], *, terminal: bool) -> None:
    """Compare help routing with Cyclopts conversion and unique control names."""
    status, out, err = _help_response([*flags, "--help"], terminal=terminal)
    switches = {}
    try:
        for flag in flags:
            name, assigned, value = flag.partition("=")
            switches[name] = cyclopts.convert(bool, [value]) if assigned else True
    except cyclopts.CycloptsError:
        switches.clear()
    if len(switches) != len(flags):
        assert status == 2, "Invalid controls accepted"
        assert not out, "Unexpected result"
        assert json.loads(err)["error"]["code"] == "INVALID_ARGUMENTS", "Control error"
        return
    assert status == 0, "Valid controls rejected"
    assert not err, "Unexpected diagnostic"
    if not terminal or switches.get("--json"):
        assert json.loads(out)["command"] == "help", "Missing JSON"
    else:
        assert out.startswith("Usage:"), "Missing terminal help"


@settings(max_examples=40, deadline=None)
@generate(
    st.lists(
        st.builds(
            lambda name, suffix: f"{name}{suffix}",
            st.sampled_from(["--json", "--no-input"]),
            st.one_of(
                st.sampled_from(["", "=true", "=0"]),
                st.text().map(lambda value: f"={value}"),
            ),
        ),
        max_size=8,
    )
)
@example(["--no-input=1", "--json=no"])
@example(["--no-input=1", "--json=no", "--no-input"])
@example(["--no-input=bad"])
def test_control_sequences(flags: list[str]) -> None:
    """Reject duplicate or invalid controls regardless of order."""
    _check_controls(flags, terminal=False)


@settings(max_examples=35, deadline=None)
@generate(st.text())
@example("true")
@example("false")
@example("1")
@example("no")
@example("")
def test_boolean_grammar(value: str) -> None:
    """Terminal JSON selection follows the installed Cyclopts grammar."""
    _check_controls([f"--json={value}"], terminal=True)
