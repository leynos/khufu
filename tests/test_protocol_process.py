"""Verify CLI protocol channels in isolated children with closed input."""

import asyncio
import json
from pathlib import Path

import pytest

from tests.protocol_wheel import run_child

_SOURCE = """
import sys
sys.path.insert(0, sys.argv[1])
from khufu.cli.protocol import invoke
from tests.protocol_wheel import _binding

sys.exit(invoke(sys.argv[2:], _binding, stdout=sys.stdout, stderr=sys.stderr))
"""


def _invoke(*args: str) -> tuple[int, str, str]:
    """Run a bounded request, for example _invoke("doctor", "--help").

    Returns
    -------
    tuple[int, str, str]
        Exit code, standard output and diagnostics.
    """
    root = Path(__file__).resolve().parents[1]
    result = asyncio.run(run_child("-c", _SOURCE, str(root), *args))
    for channel in result[1:]:
        assert "\x1b" not in channel, "Literal escape"
        assert "\\u001b" not in channel, "ANSI decoration"
    return result


@pytest.mark.parametrize("name", ["episodic", "ghillie"])
def test_consumer_pipes(name: str) -> None:
    """A complete request produces one machine result on stdout alone."""
    code, out, err = _invoke(
        "plan", "create", "--app", name, "--suite", "smoke", "--json"
    )
    assert (code, err) == (0, ""), "Consumer dispatch failed"
    assert out.count("\n") == 1, "Expected one success record"
    reply = json.loads(out)
    assert reply["status"] == "succeeded", "Wrong terminal status"
    expected = {"app": name, "suite": "smoke", "json": True}
    assert reply["result"] == expected, "Wrong consumer binding"


def test_invalid_pipes() -> None:
    """Rejected input never reaches stdout or returns the supplied value."""
    code, out, err = _invoke("doctor", "--unknown=process-canary")
    assert (code, out) == (2, ""), "Wrong invalid-input channel or exit"
    assert err.count("\n") == 1, "Expected one error"
    assert "process-canary" not in err, "Unsafe error"
    assert json.loads(err)["error"]["code"] == "INVALID_ARGUMENTS", "Wrong error"


def test_help_pipes() -> None:
    """Generated help stays machine-readable without explicit JSON selection."""
    code, out, err = _invoke("plan", "create", "--help")
    assert (code, err) == (0, ""), "Help failed"
    text = json.loads(out)["result"]["help"]
    assert "--suite" in text, "Missing option"
    assert "smoke" in text, "Missing generated options"
