"""Generate outer fields independently of the schema encoder."""

import io
import json
import typing as typ

import pytest
from hypothesis import example, given, settings
from hypothesis import strategies as st

from khufu.cli.protocol import Invocation, invoke
from khufu.schemas.envelope import Success, encode

_SCALAR = st.none() | st.booleans() | st.integers() | st.floats() | st.text()
_FIELDS = (
    _SCALAR
    | st.lists(_SCALAR, max_size=3)
    | st.lists(_SCALAR, max_size=3).map(tuple)
    | st.dictionaries(st.integers(), st.text(), max_size=2)
)


@settings(max_examples=75, deadline=None)
@given(
    key=st.sampled_from(["status", "truncated", "warnings", "next_cursor", "result"]),
    value=_FIELDS,
)
@example(key="status", value=[])
@example(key="warnings", value=("notice",))
@example(key="result", value={1: "not text"})
def test_wire_types(key: str, value: object) -> None:
    """Reject malformed fields before output and preserve every valid JSON type."""
    fields: dict[str, typ.Any] = {"result": {}, key: value}
    outcome = Success(**fields)
    valid = {
        "status": isinstance(value, str) and value in {"succeeded", "accepted"},
        "truncated": isinstance(value, bool),
        "warnings": isinstance(value, tuple) and all(isinstance(v, str) for v in value),
        "next_cursor": value is None or isinstance(value, str),
        "result": isinstance(value, dict) and not value,
    }
    out, err = io.StringIO(), io.StringIO()
    context = Invocation(lambda _: outcome, request_id_factory=lambda: "req_fixed")
    status = invoke(["doctor"], context, stdout=out, stderr=err)
    if not valid[key]:
        with pytest.raises(ValueError, match="Invalid response envelope"):
            encode(outcome, command="doctor", request_id="req_fixed")
        assert status == 70, "Malformed result accepted"
        assert not out.getvalue(), "Partial output"
        assert json.loads(err.getvalue())["error"]["code"] == "INTERNAL_ERROR", (
            "Wrong error"
        )
        return
    assert status == 0, "Valid result refused"
    assert not err.getvalue(), "Unexpected failure"
    expected = {
        "schema_version": "1.0",
        "command": "doctor",
        "request_id": "req_fixed",
        "status": "succeeded",
        "result": {},
        "warnings": [],
        "artifacts": [],
        "truncated": False,
        "next_cursor": None,
    }
    expected[key] = value
    actual = json.dumps(json.loads(out.getvalue()), sort_keys=True)
    assert actual == json.dumps(expected, sort_keys=True), "Wire types changed"
