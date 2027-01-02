"""Correlate private invocation faults without disclosing raw input."""

import io
import json
import secrets
from unittest import mock

import pytest

from khufu.cli import descriptors, protocol
from khufu.cli.protocol import Invocation, invoke
from khufu.schemas.envelope import Success


def _check_failure(context: Invocation, canary: str) -> None:
    """Require the fixed public response regardless of private diagnostics."""
    out, err = io.StringIO(), io.StringIO()
    status = invoke(["app", "get", canary], context, stdout=out, stderr=err)
    assert status == 70, "Wrong failure classification"
    assert not out.getvalue(), "Partial response"
    diagnostic = err.getvalue()
    assert canary not in diagnostic, "Private input leaked"
    assert diagnostic.count("\n") == 1, "Extra diagnostic"
    body = json.loads(diagnostic)
    assert set(body) == {"schema_version", "status", "error"}, "Failure shape changed"
    assert body["error"]["code"] == "INTERNAL_ERROR", "Wrong public error"


@pytest.mark.parametrize("stage", ["parse", "operation", "render"])
def test_correlated_fault(monkeypatch: pytest.MonkeyPatch, stage: str) -> None:
    """Only trusted identity, command and classifications reach the observer."""
    canary = secrets.token_hex(16)
    fault = RuntimeError(canary)
    factory = mock.Mock(return_value="req_bound")
    observer = mock.Mock(side_effect=fault)
    operation = mock.Mock(
        return_value=Success({canary: object()}),
        side_effect=fault if stage == "operation" else None,
    )
    context = Invocation(operation, factory, observer)
    if stage == "parse":
        # Cyclopts calls this public hook while it parses the arguments.
        hook = mock.Mock(side_effect=fault)
        monkeypatch.setattr(context.app, "config", hook)
        _check_failure(context, canary)
        hook.assert_called_once()
        operation.assert_not_called()
    else:
        _check_failure(context, canary)
        operation.assert_called_once()
    factory.assert_called_once_with()
    command = "" if stage == "parse" else "app.get"
    observer.assert_called_once_with("INTERNAL_ERROR", command, stage, "req_bound")


def test_invalid_registry(monkeypatch: pytest.MonkeyPatch) -> None:
    """A broken registry raises instead of becoming an unexplained exit 70."""
    repeated = (descriptors.COMMANDS[0],) * 2
    with pytest.raises(ValueError, match="Duplicate command"):
        Invocation(mock.Mock(), items=repeated)
    build = protocol.build_app
    monkeypatch.setattr(protocol, "build_app", lambda _items: build(repeated))
    out, err = io.StringIO(), io.StringIO()
    with pytest.raises(ValueError, match="Duplicate command"):
        invoke(["doctor"], mock.Mock(), stdout=out, stderr=err)
    assert not out.getvalue() + err.getvalue(), "Partial response"


@pytest.mark.parametrize(
    "value", [None, "", "req bad", "x" * 129, "req_bad\n", 42, "raises"]
)
def test_bad_identity(value: object) -> None:
    """Do not perform work or observe a fault with an untrusted identifier."""
    canary = secrets.token_hex(16)
    factory = mock.Mock(
        return_value=value,
        side_effect=RuntimeError(canary) if value == "raises" else None,
    )
    operation = mock.Mock(return_value=Success({}))
    observer = mock.Mock()
    _check_failure(Invocation(operation, factory, observer), canary)
    factory.assert_called_once_with()
    operation.assert_not_called()
    observer.assert_not_called()


def test_identity_order() -> None:
    """Bind a fresh identity before each operation and reuse it for output."""
    calls = mock.Mock(
        issue=mock.Mock(side_effect=["r", "x" * 128]),
        execute=mock.Mock(return_value=Success({})),
    )
    context = Invocation(calls.execute, calls.issue, calls.observe)
    for expected in ("r", "x" * 128):
        out, err = io.StringIO(), io.StringIO()
        status = invoke(["doctor"], context, stdout=out, stderr=err)
        assert status == 0, "Unexpected failure"
        assert not err.getvalue(), "Unexpected diagnostic"
        assert json.loads(out.getvalue())["request_id"] == expected, "Identity changed"
        assert calls.mock_calls == [mock.call.issue(), mock.call.execute(mock.ANY)], (
            "Identity was not allocated exactly once before execution"
        )
        calls.reset_mock()
