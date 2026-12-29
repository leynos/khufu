"""Check that help follows the generated command parser without dispatch."""

import io
import json
from unittest import mock

import pytest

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
    ("path", "variant", "arguments"),
    [
        ((), (), ()),
        (("doctor",), ("DOCTOR",), ()),
        (("app",), ("ApP",), ()),
        (("app",), ("--no-input", "APP"), ()),
        (("app", "get"), ("App", "GET"), ("Series-A",)),
        (("plan", "create"), ("PLAN", "Create"), ("--app", "GhIllie")),
        (("agent-context",), ("AGENT_CONTEXT",), ()),
    ],
)
def test_canonical_help(
    path: tuple[str, ...],
    variant: tuple[str, ...],
    arguments: tuple[str, ...],
    *,
    terminal: bool,
) -> None:
    """Canonical and normalized command paths must expose identical help."""
    expected = _response((*path, *arguments, "--help"), terminal=terminal)
    actual = _response((*variant, *arguments, "-h"), terminal=terminal)
    assert actual == expected, "Help changed with command spelling"
    if terminal:
        assert actual.strip(), "Missing human help"
    else:
        document = json.loads(actual)
        assert document["command"] == "help", "Wrong command"
        assert document["result"]["commands"], "Missing command vocabulary"


@pytest.mark.parametrize(
    "tokens",
    [
        ("UNKNOWN", "--help"),
        ("APP", "UNKNOWN", "--help"),
        ("PLAN", "CREATE", "--app", "--help"),
        ("PLAN", "CREATE", "--suite", "SMOKE", "--help"),
        ("APP", "GET", "--help", "--", "private"),
        ("DOCTOR", "--help", "private"),
    ],
)
def test_invalid_help(tokens: tuple[str, ...]) -> None:
    """Preserve option value case, delimiter handling and closed diagnostics."""
    assert_input_refused(list(tokens))
