"""Verify continuation, query binding and complete response bounds."""

import hashlib
import io
import json
import typing as typ
from unittest import mock

import hypothesis
import pytest
from hypothesis import strategies as st

from khufu.cli.protocol import Invocation, invoke
from khufu.schemas.bounds import Page, select_page
from khufu.schemas.envelope import Exit, Failure, Success, encode

if typ.TYPE_CHECKING:
    from syrupy.assertion import SnapshotAssertion


_REQUEST = "req_" + "0" * 16


def _invoke(
    outcome: Page | Failure | Success, *args: str, expected: int = 0
) -> dict[str, typ.Any]:
    """Decode the complete selected stream after independently measuring it.

    Returns
    -------
    dict
        A single decoded envelope.
    """
    out = io.StringIO()
    err = io.StringIO()
    observer = mock.Mock()
    context = Invocation(lambda _: outcome, report_error=observer)
    status = invoke(args, context, stdout=out, stderr=err)
    assert status == expected, "Unexpected exit"
    if expected != Exit.INTERNAL:
        observer.assert_not_called()
    selected, other = (err, out) if status else (out, err)
    assert not other.getvalue(), "Mixed result and error streams"
    wire = selected.getvalue().encode()
    assert len(wire) <= 65536, "Wire overflow"
    assert wire.endswith(b"\n"), "Missing newline"
    return json.loads(wire)


@pytest.mark.parametrize("limit", [0, -1, False, True, 201, 1.5, "20"])
def test_invalid_limit(limit: object) -> None:
    """Reject bool and non-integer controls before reading any record."""
    result = select_page(Page([], "r"), "app.list", {"limit": limit}, _REQUEST)
    assert isinstance(result, Failure), "Invalid limit accepted"
    assert result.exit == 2, "Wrong failure classification"


@pytest.mark.parametrize("limit", [1, 19, 20, 21, 199, 200])
def test_explicit_limit(limit: int) -> None:
    """Apply the exact list limit even on either side of the default."""
    page = Page(range(201), "rev")
    body = _invoke(page, "app", "list", "--limit", str(limit))
    assert body["result"]["items"] == list(range(limit)), "Wrong prefix"
    assert body["truncated"], "Missing truncation marker"


def test_binding(snapshot: SnapshotAssertion) -> None:
    """Bind the normalized query, command and source revision independently."""
    page = Page(range(22), "rev")
    first = _invoke(page, "app", "list")
    assert first["result"]["items"] == list(range(20)), "Wrong default"
    cursor = first["next_cursor"]
    common = ("--cursor", cursor)
    last = _invoke(page, "app", "list", "--limit", "20", "--json", *common)
    assert last["result"]["items"] == [20, 21], "Resume mismatch"
    assert last["next_cursor"] is None, "Trailing cursor"
    assert not last["truncated"], "Incorrect final page"
    stable = {k: v for k, v in last.items() if k != "request_id"}
    assert stable == snapshot, "Final page metadata changed"
    _invoke(page, "jobs", "list", *common, expected=2)
    _invoke(page, "app", "list", "--limit", "19", *common, expected=2)
    stale = _invoke(Page([], "new"), "app", "list", *common, expected=5)
    assert stale["error"]["code"] == "STALE_PAGE", "Expected revision mismatch"
    assert "revision mismatch" in stale["error"]["message"].lower(), "Vague mismatch"
    changed = _invoke(Page(range(23), "rev"), "app", "list", *common)
    assert changed["result"]["items"] == [20, 21, 22], "Producer owns the revision"


def test_log_query() -> None:
    """Check resources, filter order and whole lines including an empty line."""
    page = Page([""] * 100 + ["é"], "r", key="lines")
    args = ("logs", "get", "--job", "job_a", "--step", "build")
    first = _invoke(page, *args)
    assert first["result"]["lines"] == [""] * 100, "Default log length"
    args2 = ("logs", "get", "--step", "build", "--job", "job_a")
    tail = ("--cursor", first["next_cursor"])
    last = _invoke(page, *args2, *tail)
    assert last["result"]["lines"] == ["é"], "Filter order changed query"
    _invoke(page, *args[:-1], "deploy", *tail, expected=2)
    _invoke(page, *args2[:-1], "job_b", *tail, expected=2)


def _token(offset: int) -> str:
    """Recompute a valid checksum for an arbitrary test offset.

    Returns
    -------
    str
        A canonical test cursor.
    """

    def digest(value: object) -> str:
        """Hash the independent fixture.

        Returns
        -------
        str
            Hexadecimal checksum.
        """
        return hashlib.sha256(json.dumps(value).encode()).hexdigest()

    source = digest("rev")
    query = digest(["app.list", "items", {}, 20])
    return f"v1.{offset:016x}.{source}.{digest([query, source, offset])}"


@pytest.mark.parametrize(
    "token",
    [
        "",
        "v2",
        7,
        "x" * 512,
        _token(0),
        _token(21),
        _token(22),
        _token(20).replace("v1.", "v2."),
        _token(20)[:-1] + "x",
        _token(20).replace("00000014.", "00000013."),
    ],
)
def test_bad_token(token: object) -> None:
    """Reject invalid offsets even when their checksums are consistent."""
    result = select_page(
        Page(range(21), "rev"), "app.list", {"cursor": token}, _REQUEST
    )
    assert isinstance(result, Failure), "Invalid token accepted"
    assert result.exit == 2, "Invalid cursor was not input error"


def test_reposition() -> None:
    """An in-range offset only selects from the caller's authorized sequence."""
    page = Page(range(21), "rev")
    result = select_page(page, "app.list", {"cursor": _token(3)}, _REQUEST)
    assert isinstance(result, Success), "Valid position rejected"
    assert result.result["items"] == list(range(3, 21)), "Wrong position"


@hypothesis.given(st.lists(st.text(max_size=35), max_size=50), st.integers(1, 12))
def test_reconstruction(items: list[str], limit: int) -> None:
    """Replaying pages must recover duplicates, Unicode and ordering exactly."""
    _recover(items, limit)


@hypothesis.settings(max_examples=20, deadline=None)
@hypothesis.given(st.lists(st.integers(3000, 4800), min_size=3, max_size=8))
def test_byte_reconstruction(lengths: list[int]) -> None:
    """Force byte-limited continuation even when the row limit cannot bind."""
    items = [value for n in lengths for value in ("🙂" * n, str(n))]
    count = _recover(items, 20)
    assert count >= len(lengths), "Large records must force separate pages"


def _recover(items: list[str], limit: int) -> int:
    """Assert replay and recovery of every record within the wire budget.

    Returns
    -------
    int
        Number of responses required to reconstruct the input.
    """
    page = Page(items, "r")
    controls: dict[str, object] = {"limit": limit}
    recovered = []
    for count in range(1, len(items) + 2):
        result = select_page(page, "app.list", controls, _REQUEST)
        assert isinstance(result, Success), "Unexpected rejection"
        wire = encode(result, command="app.list", request_id=_REQUEST) + "\n"
        assert len(wire.encode()) <= 65536, "Oversized page"
        replay = select_page(page, "app.list", controls, "req_" + "1" * 16)
        assert result == replay, "Replay changed"
        values = result.result["items"]
        assert isinstance(values, list), "Missing items"
        recovered.extend(values)
        if not result.truncated:
            assert result.next_cursor is None, "Trailing cursor"
            assert recovered == items, "Lost or repeated records"
            return count
        assert values, "No progress"
        controls["cursor"] = result.next_cursor
    return pytest.fail("Continuation did not terminate")


@pytest.mark.parametrize("size", [65535, 65536, 65537])
def test_wire_size(size: int) -> None:
    """Count the newline even when the JSON alone exactly fits."""
    empty = Success({"x": ""})
    base = encode(empty, command="doctor", request_id="req_" + "0" * 16)
    payload = "x" * (size - len(base) - 1)
    outcome = Success({"x": payload})
    if size > 65536:
        body = _invoke(outcome, "doctor", expected=70)
        assert body["error"]["code"] == "RESPONSE_TOO_LARGE", "Wrong code"
    else:
        body = _invoke(outcome, "doctor")
        assert body["result"]["x"] == payload, "Payload changed"


def test_drop_cursor() -> None:
    """A complete final page can fit where a shorter continuation cannot."""
    base = encode(
        Success({"items": ["", ""]}), command="app.list", request_id="req_" + "0" * 16
    )
    items = ["x" * (65536 - len(base) - 1), ""]
    body = _invoke(Page(items, "r"), "app", "list")
    assert body["result"]["items"] == items, "Final page incorrectly rejected"
    assert body["next_cursor"] is None, "Spurious continuation"


@pytest.mark.parametrize("code", ["LOST", "x" * 70000])
def test_error_overflow(code: str) -> None:
    """Retain bounded error codes and the original non-input category."""
    body = _invoke(Failure(Exit.CONFLICT, code, "x" * 70000), "doctor", expected=5)
    expected = code if code == "LOST" else "RESPONSE_TOO_LARGE"
    assert body["error"]["code"] == expected, "Wrong error fallback"


def test_giant_record() -> None:
    """Never split a line, skip a giant record or drop metadata silently."""
    text = "🙂" * 7000
    args = ("logs", "get", "--job", "job")
    _invoke(Page([text], "rev"), *args, expected=70)
    _invoke(Page([], "rev", metadata=Success({}, warnings=(text,))), *args, expected=70)
    for separator in ("\n", "\r", "\r\n"):
        _invoke(Page([f"one{separator}two"], "rev"), *args, expected=70)


def test_encoded_overhead() -> None:
    """Escaped UTF-8 data can exhaust the byte budget before the line limit."""
    line = '🙂"\t' * 2500
    page = Page([line, line], "r")
    args = ("logs", "get", "--job", "job")
    first = _invoke(page, *args)
    last = _invoke(page, *args, "--cursor", first["next_cursor"])
    for body in (first, last):
        assert body["result"]["items"] == [line], "Wrong complete line"


def test_empty_line_bound() -> None:
    """Count separators and empty JSON strings against the byte limit."""
    records = mock.MagicMock()
    # Exhaustion would fail the operation if it tried to scan the entire source.
    records.configure_mock(**{
        "__len__.return_value": 50000,
        "__getitem__.side_effect": iter([""] * 22000),
    })
    page = Page(records, "logs")
    result = _invoke(page, "logs", "get", "--job", "job", "--limit", "1000000000")
    assert result["truncated"], "Missing continuation"
    lines = result["result"]["items"]
    assert 20000 < len(lines) < 22000, "Unexpected size"
    assert set(lines) == {""}, "Empty lines changed"


@pytest.mark.parametrize("limit", [99, 100, 101])
def test_log_limit(limit: int) -> None:
    """A positive explicit log limit overrides the default whole-line count."""
    page = Page(["message"] * 102, "r")
    args = ("logs", "get", "--job", "job", "--limit", str(limit))
    body = _invoke(page, *args)
    expected = ["message"] * limit
    assert body["result"]["items"] == expected, "Wrong log length"
    assert body["next_cursor"], "Missing log continuation"


@pytest.mark.parametrize("encoding", ["utf-8", "utf-16"])
@pytest.mark.parametrize("size", [65535, 65536, 65537])
def test_wrapper_bytes(encoding: str, size: int) -> None:
    """Inspect actual framed bytes below a newline-translating text wrapper."""
    empty = encode(Success({"x": ""}), command="doctor", request_id="req_" + "0" * 16)
    payload = "x" * (size - len(empty) - 1)
    out = io.BytesIO()
    err = io.BytesIO()
    with (
        io.TextIOWrapper(out, encoding=encoding, newline="\r\n") as stdout,
        io.TextIOWrapper(err, encoding=encoding, newline="\r\n") as stderr,
    ):
        status = invoke(
            ["doctor"], lambda _: Success({"x": payload}), stdout=stdout, stderr=stderr
        )
        stdout.flush()
        stderr.flush()
        selected, other = (out, err) if size <= 65536 else (err, out)
        assert not other.getvalue(), "Wrong stream"
        wire = selected.getvalue()
    assert len(wire) <= 65536, "Physical overflow"
    assert wire.endswith(b"}\n"), "Expected one LF"
    body = json.loads(wire.decode("utf-8"))
    if size <= 65536:
        assert status == 0, "Fitting payload rejected"
        assert len(wire) == size, "Translation changed byte length"
        assert body["result"]["x"] == payload, "Payload changed"
    else:
        assert status == 70, "Oversized payload accepted"
        assert body["error"]["code"] == "RESPONSE_TOO_LARGE", "Wrong fallback"


def test_summary_continuation() -> None:
    """Recover a report's checks with its identity and warnings on each page."""
    checks = [{"step": index} for index in range(21)]
    metadata = Success({"suite": "smoke"}, job_id="job_a", warnings=("partial",))
    page = Page(checks, "revision", key="checks", metadata=metadata)
    args = ("report", "get", "report_a", "--json")
    first = _invoke(page, *args)
    assert first["truncated"], "Missing summary continuation"
    assert first["result"]["checks"] == checks[:20], "Wrong summary prefix"
    resume = ("--cursor", first["next_cursor"])
    last = _invoke(page, *args, "--limit", "20", *resume)
    assert last["result"]["checks"] == checks[20:], "Missing final check"
    assert not last["truncated"], "Terminal summary truncated"
    assert last["next_cursor"] is None, "Trailing summary continuation"
    for body in (first, last):
        assert body["result"]["suite"] == "smoke", "Lost metadata"
        assert body["job_id"] == "job_a", "Wrong job"
        assert body["warnings"] == ["partial"], "Lost warning"
    _invoke(page, "report", "get", "report_b", *resume, expected=2)


def test_unusable_continuation() -> None:
    """A producer cannot advertise an option the command cannot parse."""
    body = _invoke(Page(range(21), "rev"), "doctor", expected=70)
    assert body["error"]["code"] == "CONTINUATION_UNAVAILABLE", "Unusable cursor"


@pytest.mark.parametrize(
    ("command", "record", "error"),
    [
        ("report.get", float("nan"), ValueError),
        ("report.get", object(), TypeError),
        ("logs.get", "one\ntwo", ValueError),
        ("logs.get", "one\rtwo", ValueError),
    ],
)
def test_invalid_producer(command: str, record: object, error: type[Exception]) -> None:
    """Surface malformed records before writing any partial result."""
    with pytest.raises(error):
        select_page(Page([record], "rev"), command, {}, _REQUEST)


def test_read_only() -> None:
    """Leave caller-owned inputs untouched when a page is selected."""
    records = [{"value": "a"}, {"value": "b"}]
    metadata = Success({"suite": "smoke"})
    page = Page(records, "r", metadata=metadata)
    operation = mock.Mock(return_value=page)
    out, err = io.StringIO(), io.StringIO()
    status = invoke(["app", "list", "--limit", "1"], operation, stdout=out, stderr=err)
    assert status == 0, "Page rejected"
    operation.assert_called_once()
    assert not err.getvalue(), "Unexpected diagnostic"
    assert json.loads(out.getvalue())["result"]["items"] == records[:1], "Wrong slice"
    assert records == [{"value": "a"}, {"value": "b"}], "Records mutated"
    assert page.metadata == Success({"suite": "smoke"}), "Metadata mutated"


@pytest.mark.parametrize(
    ("outcome", "code"),
    [
        (Page(range(21), "r"), "CONTINUATION_UNAVAILABLE"),
        (Page(["x" * 70000], "r"), "RESPONSE_TOO_LARGE"),
        (Success({"private": "x" * 70000}), "RESPONSE_TOO_LARGE"),
    ],
)
def test_observe_render_fault(outcome: Page | Success, code: str) -> None:
    """A failed private observer cannot replace the bounded public error."""
    expected = _invoke(outcome, "doctor", expected=70)
    observer = mock.Mock(side_effect=RuntimeError("private"))
    factory = mock.Mock(return_value=_REQUEST)
    context = Invocation(lambda _: outcome, factory, observer)
    out, err = io.StringIO(), io.StringIO()
    status = invoke(["doctor"], context, stdout=out, stderr=err)
    assert status == 70, "Wrong internal failure category"
    assert not out.getvalue(), "Partial response"
    factory.assert_called_once_with()
    observer.assert_called_once_with(code, "doctor", "render", _REQUEST)
    assert _REQUEST not in err.getvalue(), "Private ID in public error"
    assert json.loads(err.getvalue()) == expected, "Observer changed public output"
