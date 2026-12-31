"""Check actual protocol channels against independent expectations.

Drive khufu.cli.protocol.invoke with controlled operation results. Compare
wire documents and shell statuses with independent examples so changes to
the envelope encoder cannot silently redefine the expected contract.
"""

import io
import json
import secrets
import typing as typ
from unittest import mock

import pytest
from hypothesis import example, given, settings
from hypothesis import strategies as st

from khufu.cli import protocol
from khufu.cli.protocol import invoke
from khufu.schemas import envelope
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
    actual = json.dumps(json.loads(text), sort_keys=True)
    assert actual == json.dumps(expected, sort_keys=True), "Invalid input schema"
    assert text.count("\n") == 1, "Extra output"
    assert "private" not in text, "Leaked supplied text"


def assert_input_refused(argv: list[str]) -> None:
    """Fail if invalid input causes an operation or produces extra output."""
    out, err = io.StringIO(), io.StringIO()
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
        ["app", "unknown", "episodic", "--help"],
        ["app", "get", "episodic", "extra", "-h"],
        ["plan", "create", "--app", "--help"],
        ["plan", "create", "--suite=wrong", "--help"],
        ["plan", "create", "--unknown", "--help"],
        ["plan", "create", "--app", "a", "--app", "b", "-h"],
        ["doctor", "--help", "-h"],
        ["plan", "create", "--app", "--json", "ghillie", "--help"],
        ["app", "get", "--help", "unexpected"],
        ["app", "get", "--help", "--", "bad"],
    ],
)
def test_bad_option(argv: list[str], capfd: pytest.CaptureFixture[str]) -> None:
    """Reject malformed input before dispatch with no parser side effects."""
    assert_input_refused(argv)
    captured = capfd.readouterr()
    assert not captured.out, "Invalid command bypassed stdout routing"
    assert not captured.err, "Invalid command bypassed stderr routing"


@settings(max_examples=30, deadline=None)
@given(
    st.sampled_from([
        ["doctor"],
        ["plan", "create", "--app", "episodic", "--suite", "smoke"],
        ["app", "get", "ghillie"],
    ]),
    st.text(),
)
def test_bad_tokens(prefix: list[str], suffix: str) -> None:
    """An unknown option cannot become an operation by varying its value."""
    assert_input_refused([*prefix, "--unknown=" + suffix, "--json"])


@settings(max_examples=35, deadline=None)
@given(
    st.lists(
        st.one_of(
            st.text(),
            st.sampled_from([
                "doctor",
                "app",
                "get",
                "plan",
                "create",
                "--app",
                "--suite",
                "smoke",
                "--",
                "-h",
                "--json",
                "--help",
                "--version",
                "--no-input",
            ]),
        ),
        max_size=8,
    )
)
@example(["doctor"])
def test_arbitrary_tokens(tokens: list[str]) -> None:
    """Any vector yields a valid request, help, or a structured input failure."""
    operation = mock.Mock(return_value=Success({}))
    out, err = io.StringIO(), io.StringIO()
    status = invoke(tokens, operation, stdout=out, stderr=err)
    if tokens == ["doctor"]:
        assert status == 0, "Rejected a valid command"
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


def test_canary() -> None:
    """Check the record before encoding and both streams without leaking inputs."""
    probe = mock.Mock(wraps=json.dumps)
    secret = secrets.token_hex(18)
    err = io.StringIO()
    out = io.StringIO()
    with mock.patch.object(envelope, "json", mock.Mock(dumps=probe)):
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
    [
        ("extra", True),
        ("status", "succeeded"),
        ("schema_version", 1),
        ("error", None),
        ("retryable", 0),
    ],
)
def test_schema_controls(field: str, value: object) -> None:
    """Check the independent error oracle against single-field corruptions."""
    err = io.StringIO()
    status = invoke([], mock.Mock(), stdout=io.StringIO(), stderr=err)
    assert status == 2, "Wrong exit for missing command"
    _check_input(err.getvalue())
    body = json.loads(err.getvalue())
    if field == "retryable":
        body["error"][field] = value
    elif value is None:
        del body[field]
    else:
        body[field] = value
    with pytest.raises(AssertionError, match="Invalid input schema"):
        _check_input(json.dumps(body) + "\n")


def test_populated_error() -> None:
    """Compare every optional error field and its JSON type on stderr."""
    outcome = Failure(
        Exit.INVALID_INPUT,
        "BAD_SUITE",
        "Unknown suite",
        field="suite",
        received="missing",
        allowed=("smoke",),
        retryable=True,
        job_id="job_sample",
        step="validate",
        suggested_argv=("khufu", "doctor"),
    )
    out, err = io.StringIO(), io.StringIO()
    status = invoke(["doctor"], lambda _: outcome, stdout=out, stderr=err)
    assert status == 2, "Wrong exit"
    assert not out.getvalue(), "Unexpected result"
    expected = {
        "schema_version": "1.0",
        "status": "error",
        "error": {
            "code": "BAD_SUITE",
            "message": "Unknown suite",
            "field": "suite",
            "received": "missing",
            "allowed": ["smoke"],
            "retryable": True,
            "job_id": "job_sample",
            "step": "validate",
            "suggested_argv": ["khufu", "doctor"],
        },
    }
    actual = json.dumps(json.loads(err.getvalue()), sort_keys=True)
    assert actual == json.dumps(expected, sort_keys=True), "Invalid populated error"


class UnexpectedError(Exception):
    """Represent an application exception unknown to the CLI."""


@pytest.mark.parametrize(
    "defect",
    [
        AssertionError("private"),
        UnexpectedError("private"),
        {"status": "private"},
        {"truncated": 1},
        {"warnings": (False,)},
        {"artifacts": "private"},
        {"job_id": 1},
        {"environment_id": False},
        {"next_cursor": []},
        {"result": ["private"]},
        {"result": {1: "private"}},
        {"summary": 1},
        *(
            {"failure": {key: value}}
            for key, value in (
                ("code", 1),
                ("message", False),
                ("field", 2),
                ("received", []),
                ("job_id", True),
                ("step", {}),
                ("retryable", 1),
                ("allowed", ["a"]),
                ("allowed", (1,)),
                ("suggested_argv", ["arg"]),
                ("suggested_argv", (False,)),
            )
        ),
    ],
)
def test_operation_defects(defect: Exception | dict[str, typ.Any]) -> None:
    """Contain application failures and serializable malformed records."""
    if isinstance(defect, Exception):
        operation = mock.Mock(side_effect=defect)
    elif "failure" in defect:
        fields = {"code": "private", "message": "private"} | defect["failure"]
        operation = mock.Mock(return_value=Failure(Exit.CONFLICT, **fields))
    else:
        defect.setdefault("result", {})
        operation = mock.Mock(return_value=Success(**defect))
    out = io.StringIO()
    err = io.StringIO()
    status = invoke(["doctor"], operation, stdout=out, stderr=err)
    operation.assert_called_once()
    assert status == 70, "Defect escaped classification"
    assert not out.getvalue(), "Partial response"
    assert "private" not in err.getvalue(), "Exposed internal details"
    assert json.loads(err.getvalue())["error"]["code"] == "INTERNAL_ERROR", "Wrong code"


def _check_success(text: str, *, accepted: bool) -> None:
    """Compare every field and JSON type against a fixed external witness."""
    expected = {
        "schema_version": "1.0",
        "status": "accepted" if accepted else "succeeded",
        "command": "doctor",
        "request_id": "req_sample",
        "result": {"ready": True},
        "artifacts": ["report"],
        "warnings": ["sample"],
        "truncated": False,
        "next_cursor": None,
    }
    if accepted:
        expected.update(job_id="job_sample", environment_id="env_sample")
    actual = json.dumps(json.loads(text), sort_keys=True)
    assert actual == json.dumps(expected, sort_keys=True), "Invalid success schema"


@pytest.mark.parametrize("accepted", [False, True])
def test_success_schema(*, accepted: bool) -> None:
    """Exercise exact emitted bytes and prove that the oracle detects drift."""
    outcome = Success(
        {"ready": True},
        status="accepted" if accepted else "succeeded",
        job_id="job_sample" if accepted else None,
        environment_id="env_sample" if accepted else None,
        artifacts=("report",),
        warnings=("sample",),
    )
    out = io.StringIO()
    err = io.StringIO()
    context = protocol.Invocation(
        lambda _: outcome, request_id_factory=lambda: "req_sample"
    )
    status = invoke(["doctor"], context, stdout=out, stderr=err)
    assert status == 0, "Unexpected failure"
    assert not err.getvalue(), "Unexpected diagnostic"
    _check_success(out.getvalue(), accepted=accepted)
    body = json.loads(out.getvalue())
    for key in body:
        missing = body.copy()
        del missing[key]
        with pytest.raises(AssertionError, match="Invalid success schema"):
            _check_success(json.dumps(missing), accepted=accepted)
    for patch in ({"extra": True}, {"status": "error"}, {"truncated": 0}):
        with pytest.raises(AssertionError, match="Invalid success schema"):
            _check_success(json.dumps(body | patch), accepted=accepted)
