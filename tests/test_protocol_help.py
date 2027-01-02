"""Check that help follows the generated command parser without dispatch."""

import io
import json
from unittest import mock

import pytest

from khufu.cli.descriptors import COMMANDS
from khufu.cli.protocol import Invocation, invoke
from tests.test_protocol import assert_input_refused
from tests.test_protocol_channels import Terminal


def _response(tokens: tuple[str, ...], *, terminal: bool) -> str:
    """Capture successful help with a stable request identity.

    Returns
    -------
    str
        Terminal summary or JSON document.
    """
    operation = mock.Mock()
    context = Invocation(operation, request_id_factory=lambda: "req_0123456789abcdef")
    out = Terminal() if terminal else io.StringIO()
    err = io.StringIO()
    status = invoke(tokens, context, stdout=out, stderr=err)
    operation.assert_not_called()
    assert status == 0, err.getvalue()
    assert not err.getvalue(), "Unexpected diagnostic"
    return out.getvalue()


@pytest.mark.parametrize("terminal", [True, False])
@pytest.mark.parametrize(
    ("path", "variant"),
    [
        ((), ()),
        (("doctor",), ("doctor",)),
        (("app",), ("--no-input", "app")),
        (("app", "get"), ("app", "get", "Series-A")),
        (("plan", "create"), ("plan", "create", "--app", "GhIllie")),
        (("agent-context",), ("agent-context",)),
        (("app", "get"), ("--no-input", "app", "get", "Series-A")),
        (("app", "get"), ("app", "--no-input", "get", "Series-A")),
        (("plan", "create"), ("--json=false", "plan", "create", "--app", "GhIllie")),
    ],
)
def test_canonical_help(
    path: tuple[str, ...],
    variant: tuple[str, ...],
    *,
    terminal: bool,
) -> None:
    """Supplied arguments and global controls must not change the help."""
    expected = _response((*path, "--help"), terminal=terminal)
    actual = _response((*variant, "-h"), terminal=terminal)
    assert actual == expected, "Help changed with supplied arguments"
    if terminal:
        assert actual.strip(), "Missing human help"
    else:
        document = json.loads(actual)
        assert document["command"] == "help", "Wrong command"
        assert document["result"]["commands"], "Missing command vocabulary"


@pytest.mark.parametrize(
    "tokens",
    [
        ("unknown", "--help"),
        ("app", "unknown", "--help"),
        ("plan", "create", "--app", "--help"),
        ("plan", "create", "--suite", "SMOKE", "--help"),
        ("app", "get", "--help", "--", "private"),
        ("doctor", "--help", "private"),
        ("DOCTOR", "--help"),
        ("ApP", "--help"),
        ("--no-input", "APP", "--help"),
        ("app", "GET", "Series-A", "--help"),
        ("PLAN", "create", "--app", "ghillie", "--help"),
        ("AGENT_CONTEXT", "-h"),
        ("agent_context", "-h"),
        ("--no-input", "app", "Series-A", "--help"),
        ("--no-input", "app", "get", "Series-A", "extra", "--help"),
        ("--no-input", "plan", "create", "--suite", "SMOKE", "--help"),
        ("--no-input", "plan", "create", "--app", "--json", "--help"),
    ],
)
def test_invalid_help(tokens: tuple[str, ...]) -> None:
    """Refuse undeclared names, malformed values and trailing operands."""
    assert_input_refused(list(tokens))


def test_custom_vocabulary() -> None:
    """Help and requests must describe the same supplied descriptors."""
    items = tuple(item for item in COMMANDS if item.path[0] == "app")
    context = Invocation(mock.Mock(), items=items)
    out = io.StringIO()
    status = invoke(["--help"], context, stdout=out, stderr=io.StringIO())
    assert status == 0, "Help refused"
    names = [" ".join(item.path) for item in items]
    assert json.loads(out.getvalue())["result"] == {"commands": names}, "Help diverged"
    for tokens in (["doctor"], ["doctor", "--help"]):
        status = invoke(tokens, context, stdout=io.StringIO(), stderr=io.StringIO())
        assert status == 2, "Undeclared command accepted"
