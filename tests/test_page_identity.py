"""Verify stable request identity costs at the pageable wire boundary."""

import io
import json
from unittest import mock

import pytest

from khufu.cli.protocol import Invocation, invoke
from khufu.schemas.bounds import Page
from khufu.schemas.envelope import Success, encode

_FIRST = "req_" + "a" * 16
_LAST = "req_" + "b" * 16


def test_injected_page_identity() -> None:
    """Size the terminal page using exactly the identifier sent to the client."""
    request_id = _FIRST
    empty = encode(
        Success({"items": [""]}), command="report.get", request_id=request_id
    )
    row = "x" * (65536 - len(empty.encode()) - 1)
    factory = mock.Mock(return_value=request_id)
    operation = mock.Mock(return_value=Page([row], "revision"))
    context = Invocation(operation, request_id_factory=factory)
    out, err = io.StringIO(), io.StringIO()
    status = invoke(["report", "get", "report_a"], context, stdout=out, stderr=err)
    assert status == 0, "Fitting summary rejected"
    factory.assert_called_once_with()
    operation.assert_called_once()
    assert not err.getvalue(), "Unexpected diagnostic"
    wire = out.getvalue()
    assert len(wire.encode()) == 65536, "Wrong page budget"
    assert json.loads(wire)["request_id"] == request_id, "Identity changed"


@pytest.mark.parametrize("invalid", ["short", "x" * 21, "x" * 19 + "é"])
def test_identity_replay(invalid: str) -> None:
    """Reject changed encoded widths and allow replay with a fresh valid ID."""
    factory = mock.Mock(side_effect=[_FIRST, _FIRST, invalid, _LAST])
    empty = encode(Success({"items": [""]}), command="app.list", request_id=_LAST)
    row = "y" * (65536 - len(empty.encode()) - 1)
    context = Invocation(lambda _: Page(["head", row], "r"), request_id_factory=factory)
    args = ["app", "list", "--limit", "1"]
    for index in range(4):
        out, err = io.StringIO(), io.StringIO()
        status = invoke(args, context, stdout=out, stderr=err)
        if index == 2:
            assert status == 70, "Invalid request ID width accepted"
            assert not out.getvalue(), "Partial response emitted"
            error = json.loads(err.getvalue())["error"]
            assert error["code"] == "INTERNAL_ERROR", "Wrong failure"
            continue
        assert status == 0, "Valid page rejected"
        assert not err.getvalue(), "Unexpected diagnostic"
        body = json.loads(out.getvalue())
        if index == 0:
            assert body["result"]["items"] == ["head"], "Invalid prefix"
            args.extend(("--cursor", body["next_cursor"]))
        else:
            assert body["result"]["items"] == [row], "Replay changed"
            assert body["next_cursor"] is None, "Trailing cursor"
            assert len(out.getvalue().encode()) == 65536, "Unexpected wire size"
    assert body["request_id"] == _LAST, "Replay reused the old identity"
