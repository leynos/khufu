"""Check actual protocol channels against independent expectations."""

import io
import json
import secrets
import typing as typ
from unittest import mock

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from khufu.cli import protocol
from khufu.cli.protocol import invoke
from khufu.schemas.envelope import Exit, Failure, Success, encode

if typ.TYPE_CHECKING:
    from syrupy.assertion import SnapshotAssertion


def _check_input(text: str) -> None:
    """Require one exact, independently specified input error."""
    expected = {
        "schema_version": "1.0",
        "status": "error",
        "error": {
            "code": "INVALID_ARGUMENTS",
            "message": "Invalid command or arguments. Check command help.",
            "field": None,
            "received": None,
            "allowed": [],
            "retryable": False,
            "suggested_argv": ["khufu", "--help"],
        },
    }
    assert json.loads(text) == expected, "Invalid input schema"
    assert text.count("\n") == 1, "Extra output"


def _reject(argv: list[str]) -> None:
    """Fail if invalid input causes an operation or produces extra output."""
    out = io.StringIO()
    err = io.StringIO()
    operation = mock.Mock()
    status = invoke(argv, operation, stdout=out, stderr=err)
    operation.assert_not_called()
    assert status == 2, "Unexpected input status"
    assert not out.getvalue(), "Unexpected stdout"
    _check_input(err.getvalue())


@pytest.mark.parametrize(
    "argv",
    [
        [],
        ["--version"],
        ["plan"],
        ["doctor", "--unknown"],
        ["plan", "create", "--app"],
        ["plan", "create", "--app", "ghillie", "--suite", "wrong"],
        ["unknown", "--help"],
    ],
)
def test_bad_option(argv: list[str], capfd: pytest.CaptureFixture[str]) -> None:
    """Reject malformed input before dispatch with no parser side effects."""
    _reject(argv)
    assert capfd.readouterr() == ("", ""), "Parser wrote directly to terminal"


@settings(max_examples=30, deadline=None)
@given(st.sampled_from([["doctor"], ["plan", "create"]]), st.text())
def test_bad_tokens(prefix: list[str], suffix: str) -> None:
    """An unknown option cannot become an operation by varying its value."""
    _reject([*prefix, "--unknown=" + suffix, "--json"])


@settings(max_examples=35, deadline=None)
@given(
    st.lists(
        st.one_of(st.text(), st.sampled_from(["doctor", "--json", "--help"])),
        max_size=8,
    )
)
def test_arbitrary_tokens(tokens: list[str]) -> None:
    """Any vector yields a valid request, help, or a structured input failure."""
    operation = mock.Mock(return_value=Success({}))
    out = io.StringIO()
    err = io.StringIO()
    status = invoke(tokens, operation, stdout=out, stderr=err)
    if status == 2:
        operation.assert_not_called()
        assert not out.getvalue(), "Unexpected result"
        _check_input(err.getvalue())
        return
    assert status == 0, "Unclassified parse failure"
    assert not err.getvalue(), "Unexpected diagnostic"
    body = json.loads(out.getvalue())
    if body["command"] == "help":
        operation.assert_not_called()
        assert body["result"]["commands"], "Help is empty"
    else:
        operation.assert_called_once()
        expected = ".".join(operation.call_args.args[0].command.path)
        assert body["command"] == expected, "Wrong command"


def test_canary(monkeypatch: pytest.MonkeyPatch) -> None:
    """Check the record before encoding and both streams without leaking inputs."""
    probe = mock.Mock(wraps=encode)
    monkeypatch.setattr(protocol, "encode", probe)
    secret = secrets.token_hex(18)
    err = io.StringIO()
    out = io.StringIO()
    status = invoke(
        ["doctor", "--bad=\x1b[31m" + secret], mock.Mock(), stdout=out, stderr=err
    )
    probe.assert_called_once()
    for value in (str(probe.call_args), out.getvalue(), err.getvalue()):
        if secret in value or "\x1b" in value:
            pytest.fail("Unsafe input crossed the output boundary")
    assert status == 2, "Wrong failure category"
    _check_input(err.getvalue())


@pytest.mark.parametrize("value", [float("inf"), float("nan"), object()])
def test_internal(value: object) -> None:
    """Never start writing a success before the entire response is encoded."""
    out = io.StringIO()
    err = io.StringIO()
    result = Success({"partial": "start", "bad": value})
    status = invoke(["doctor"], lambda _: result, stdout=out, stderr=err)
    assert status == 70, "Invalid result escaped"
    assert not out.getvalue(), "Partial response"
    assert json.loads(err.getvalue())["error"]["code"] == "INTERNAL_ERROR", "Wrong code"


def test_taxonomy() -> None:
    """Check all classifications against design table 4."""
    expected = {
        "SUCCESS": 0,
        "INVALID_INPUT": 2,
        "HOST_PREREQUISITE": 3,
        "MISSING_RESOURCE": 4,
        "CONFLICT": 5,
        "POLICY_REFUSAL": 6,
        "EXECUTION_FAILURE": 7,
        "VALIDATION_FAILED": 8,
        "DEADLINE": 9,
        "INDETERMINATE": 10,
        "INTERNAL": 70,
        "CLIENT_INTERRUPTED": 130,
    }
    assert Exit.__members__ == expected, "Taxonomy drift"
    with pytest.raises(ValueError, match="error exit"):
        Failure(Exit.SUCCESS, "IMPOSSIBLE", "Wrong category")


@pytest.mark.parametrize(
    "outcome",
    [
        Success({"schema_version": "2.0"}),
        Success(
            {}, status="accepted", job_id="job_example", environment_id="env_example"
        ),
        Failure(
            Exit.INDETERMINATE,
            "UNKNOWN",
            "Lost worker",
            job_id="job_example",
            step="start",
        ),
    ],
)
def test_variants(outcome: Success | Failure, snapshot: SnapshotAssertion) -> None:
    """Capture stable versions and prove optional identities are omitted."""
    result = json.loads(encode(outcome, command="run.create", request_id="req_sample"))
    assert result == snapshot, "Envelope shape changed"
    assert result["schema_version"] == "1.0", "Payload version escaped"
    if isinstance(outcome, Success):
        assert result["status"] == outcome.status, "Wrong submission state"
        assert ("job_id" in result) == bool(outcome.job_id), "Unexpected identity"
    else:
        assert result["error"]["step"] == "start", "Missing failure context"


@pytest.mark.parametrize(
    ("field", "value"),
    [("extra", True), ("status", "succeeded"), ("schema_version", 1), ("error", None)],
)
def test_schema_controls(field: str, value: object) -> None:
    """Check the independent error oracle against single-field corruptions."""
    err = io.StringIO()
    invoke([], mock.Mock(), stdout=io.StringIO(), stderr=err)
    body = json.loads(err.getvalue())
    if value is None:
        del body[field]
    else:
        body[field] = value
    with pytest.raises(AssertionError, match="Invalid input schema"):
        _check_input(json.dumps(body) + "\n")
