"""Verify stable request identity costs at the pageable wire boundary."""

import io
import json
from unittest import mock

import pytest

from khufu.cli import protocol
from khufu.schemas.bounds import Page, select_page
from khufu.schemas.envelope import Failure, Success, encode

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
    context = protocol.Invocation(operation, request_id_factory=factory)
    out, err = io.StringIO(), io.StringIO()
    status = protocol.invoke(
        ["report", "get", "report_a"], context, stdout=out, stderr=err
    )
    assert status == 0, "Fitting summary rejected"
    factory.assert_called_once_with()
    operation.assert_called_once()
    assert not err.getvalue(), "Unexpected diagnostic"
    wire = out.getvalue()
    assert len(wire.encode()) == 65536, "Wrong page budget"
    assert json.loads(wire)["request_id"] == request_id, "Identity changed"


def test_malformed_page_identity() -> None:
    """Reject an invalid ID even when its encoded width fits the page."""
    operation = mock.Mock(return_value=Page(["head"], "revision"))
    observer = mock.Mock()
    factory = mock.Mock(return_value="x" * 19 + " ")
    context = protocol.Invocation(operation, factory, observer)
    out, err = io.StringIO(), io.StringIO()
    status = protocol.invoke(["app", "list"], context, stdout=out, stderr=err)
    factory.assert_called_once_with()
    operation.assert_not_called()
    observer.assert_not_called()
    assert status == 70, "Invalid identity accepted"
    assert not out.getvalue(), "Partial response emitted"
    error = json.loads(err.getvalue())["error"]
    assert error["code"] == "INTERNAL_ERROR", "Wrong failure"


@pytest.mark.parametrize("invalid", ["short", "x" * 21, "x" * 19 + "é"])
def test_identity_replay(invalid: str) -> None:
    """Reject changed encoded widths and allow replay with a fresh valid ID."""
    factory = mock.Mock(side_effect=[_FIRST, _FIRST, invalid, _LAST])
    empty = encode(Success({"items": [""]}), command="app.list", request_id=_LAST)
    row = "y" * (65536 - len(empty.encode()) - 1)
    context = protocol.Invocation(
        lambda _: Page(["head", row], "r"), request_id_factory=factory
    )
    args = ["app", "list", "--limit", "1"]
    for index in range(4):
        out, err = io.StringIO(), io.StringIO()
        status = protocol.invoke(args, context, stdout=out, stderr=err)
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


def _read_logs(
    page: Page, cursor: str | None = None
) -> tuple[list[str], str | None, int]:
    """Measure the complete machine response including its final newline.

    Returns
    -------
    tuple[list[str], str | None, int]
        Lines, optional continuation and physical byte count.
    """
    args = ["logs", "get", "--job", "job"]
    if cursor:
        args.extend(("--cursor", cursor))
    out, err = io.StringIO(), io.StringIO()
    context = protocol.Invocation(lambda _: page, request_id_factory=lambda: _FIRST)
    status = protocol.invoke(args, context, stdout=out, stderr=err)
    assert status == 0, "Fitting log page rejected"
    assert not err.getvalue(), "Unexpected diagnostic"
    wire = out.getvalue()
    assert wire.endswith("\n"), "Missing final newline"
    size = len(wire.encode())
    assert size <= 65536, "Oversized log response"
    body = json.loads(wire)
    assert body["request_id"] == _FIRST, "Unexpected wire identity"
    return body["result"]["items"], body["next_cursor"], size


@pytest.mark.parametrize("size", [65196, 65197])
def test_cursor_reservation(size: int) -> None:
    """A record fitting alone may still be too large for a continuing page."""
    line = "x" * size
    page = Page([line, line], "rev")
    first, token, length = _read_logs(page)
    assert length == 65536 + size - 65197, "Unexpected cursor reservation"
    assert token, "Missing continuation"
    last, end, _ = _read_logs(page, token)
    assert first + last == [line, line], "Lost or repeated log line"
    assert end is None, "Trailing cursor"


@pytest.mark.parametrize(("size", "count"), [(65193, 2), (65194, 2), (65195, 1)])
def test_cursor_moves_one_record(size: int, count: int) -> None:
    """A leading empty line adds three bytes and a safe continuation point."""
    lines = ["", "x" * size, "tail" * 100]
    page = Page(lines, "rev")
    items, token, _ = _read_logs(page)
    assert items == lines[:count], "Incorrect first page"
    assert token, "Missing continuation"
    while token and len(items) < len(lines):
        more, token, _ = _read_logs(page, token)
        assert more, "Cursor did not advance"
        items.extend(more)
    assert items == lines, "Replayed records changed"
    assert token is None, "Trailing cursor"


def test_indivisible_continuation() -> None:
    """Reject an oversized first page even though the same line fits alone."""
    line = "x" * 65198
    page = Page([line, line], "rev")
    # Inspect before the protocol can hide a one-byte overflow.
    selected = select_page(page, "logs.get", {"job": "job"}, _FIRST)
    assert isinstance(selected, Failure), "Cursor budget exceeded"
    assert selected.code == "RESPONSE_TOO_LARGE", "Wrong rejection"
    items, cursor, _ = _read_logs(Page([line], "rev"))
    assert items == [line], "Terminal line rejected"
    assert cursor is None, "Trailing cursor"


def test_renderer_only_classifies_overflow() -> None:
    """The renderer reports its final classification without observing a fault."""
    identity = protocol._Identity("doctor", _FIRST)
    outcome = Success({"items": ["x" * 65536]})
    with mock.patch.object(protocol, "_observe") as observe:
        rendered = protocol._render(identity, outcome, machine=True)
    observe.assert_not_called()
    status, message, code = rendered
    assert status == 70, "Wrong overflow status"
    assert code == "RESPONSE_TOO_LARGE", "Lost the final classification"
    assert json.loads(message)["error"]["code"] == code, "Wrong public error"
