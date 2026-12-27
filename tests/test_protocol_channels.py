"""Verify terminal policy and client interruption."""

import io
import json
from unittest import mock

import pytest
from pytest_bdd import given, scenario, then, when

from khufu.cli.protocol import invoke
from khufu.schemas.envelope import Exit, Failure, Success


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
    ("argv", "expected"),
    [
        (["doctor"], "doctor succeeded"),
        (["--help"], "Commands"),
        (["plan", "--help"], "plan create"),
    ],
)
def test_terminal_summary(argv: list[str], expected: str) -> None:
    """Render static summaries with no interactive prompts."""
    out = Terminal()
    err = io.StringIO()
    status = invoke(argv, lambda _: Success({}), stdout=out, stderr=err)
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
def test_command_help(*, machine: bool, capfd: pytest.CaptureFixture[str]) -> None:
    """Render the generated leaf options on the selected channel only."""
    operation = mock.Mock()
    out = Terminal()
    err = io.StringIO()
    tokens = ["plan", "create", "--help"]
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
