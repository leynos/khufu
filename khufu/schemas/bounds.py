"""Select complete records for the bounded version 1.0 wire response.

The CLI protocol passes Page outcomes to select_page, which uses the envelope
encoder to budget items and bind continuation cursors to the same revision.
wire_size counts UTF-8 bytes including LF against WIRE_LIMIT (65,536 bytes).
TOO_LARGE reports an indivisible record or metadata that cannot fit.
"""

import dataclasses as dc
import hashlib
import json
import re
import typing as typ

from khufu.schemas.envelope import Exit, Failure, Success, encode

if typ.TYPE_CHECKING:
    import collections.abc as cabc

WIRE_LIMIT = 65_536
_ID_WIDTH = len(json.dumps("req_" + "0" * 16))
_LIST_MAX = 200
_SEEK = re.compile(r"v2\.([0-9a-f]{64})\.([0-9a-f]{64})\.[0-9a-f]{64}")
_TOKEN = re.compile(r"v1\.([0-9a-f]{16})\.([0-9a-f]{64})\.[0-9a-f]{64}")
_INVALID = Failure(Exit.INVALID_INPUT, "INVALID_PAGE", "Invalid limit or cursor.")
_STALE = Failure(Exit.CONFLICT, "STALE_PAGE", "Revision mismatch. Restart the query.")
TOO_LARGE = Failure(
    Exit.INTERNAL, "RESPONSE_TOO_LARGE", "Response exceeds the byte limit."
)


@dc.dataclass(frozen=True, slots=True)
class Page:
    """Supply complete records and a producer-owned revision covering metadata.

    For example, Page(("episodic", "ghillie"), "apps-1") exposes two items.
    """

    records: cabc.Sequence[object]
    revision: str
    _: dc.KW_ONLY
    key: str = "items"
    anchors: tuple[bytes, ...] | None = None
    metadata: Success = dc.field(default_factory=lambda: Success({}))

    @staticmethod
    def record_cost(item: object, prior: list[object], *, logs: bool) -> int:
        """Measure the bytes this entry adds to the selected array.

        Returns
        -------
        int
            Escaped JSON bytes and the comma after an earlier entry.
        """
        return _cost(item, logs=logs) - int(not prior)

    def result(self, items: list[object], cursor: str | None) -> Success:
        """Attach the selected records without mutating shared metadata.

        Returns
        -------
        Success
            A page with a continuation only when more records remain.
        """
        return dc.replace(
            self.metadata,
            result={**self.metadata.result, self.key: items},
            truncated=cursor is not None,
            next_cursor=cursor,
        )


def wire_size(document: str) -> int:
    """Count UTF-8 bytes including the protocol newline.

    Returns
    -------
    int
        For example, wire_size("{}") is three.
    """
    return len(document.encode("utf-8")) + 1


def _digest(value: object) -> str:
    """Bind canonical public query data without echoing it in the token.

    Returns
    -------
    str
        A deterministic checksum that confers no authority.
    """
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


@dc.dataclass(frozen=True, slots=True)
class _Query:
    """Keep replay scope and size policy independent of mutable cursor state."""

    source: str
    binding: str
    limit: int
    logs: bool
    anchors: tuple[bytes, ...] | None

    def token(self, offset: int) -> str:
        """Encode a fixed-width continuation.

        Returns
        -------
        str
            A versioned token scoped to this source and request.
        """
        if self.anchors is not None:
            anchor = self.anchors[offset - 1] if offset else bytes(32)
            return _seek_token(self.binding, self.source, anchor.hex())
        check = _digest((self.binding, self.source, offset))
        return f"v1.{offset:016x}.{self.source}.{check}"


def _seek_token(binding: str, source: str, anchor: str) -> str:
    """Bind the final returned identity to the revision and effective query.

    Returns
    -------
    str
        A fixed-width continuation that conveys no authority.
    """
    check = _digest((binding, source, anchor))
    return f"v2.{anchor}.{source}.{check}"


def list_window(
    command: str, values: cabc.Mapping[str, object]
) -> tuple[bytes, int] | Failure:
    """Validate a keyset query before opening its bounded window.

    Returns
    -------
    tuple[bytes,int] | Failure
        For example, an unfiltered first list page starts at b"" and reads 21.
    """
    query = _query(Page([], ""), command, values)
    if isinstance(query, Failure):
        return query
    cursor = values.get("cursor")
    if cursor is None:
        return b"", query.limit + 1
    if not isinstance(cursor, str) or not (match := _SEEK.fullmatch(cursor)):
        return _INVALID
    if cursor != _seek_token(query.binding, match[2], match[1]):
        return _INVALID
    return bytes.fromhex(match[1]), query.limit + 1


def _cursor_offset(query: _Query, cursor: object, size: int) -> int | Failure:
    """Check structure and range before selecting any records.

    Returns
    -------
    int | Failure
        A start position or a safe rejection.
    """
    if cursor is None:
        return 0
    if query.anchors is not None:
        return _seek_offset(query, cursor)
    if not isinstance(cursor, str) or not (match := _TOKEN.fullmatch(cursor)):
        return _INVALID
    offset = int(match[1], 16)
    if match[2] != query.source:
        return _STALE
    if not 0 < offset < size:
        return _INVALID
    return offset if cursor == query.token(offset) else _INVALID


def _seek_offset(query: _Query, cursor: object) -> int | Failure:
    """Verify the revision of an already selected keyset window.

    Returns
    -------
    int | Failure
        Zero within the window, or a stale or invalid continuation.
    """
    if not isinstance(cursor, str) or not (match := _SEEK.fullmatch(cursor)):
        return _INVALID
    if match[2] != query.source:
        return _STALE
    return (
        0 if cursor == _seek_token(query.binding, query.source, match[1]) else _INVALID
    )


def _query(
    page: Page, command: str, values: cabc.Mapping[str, object]
) -> _Query | Failure:
    """Normalize page controls independently from resource and filter arguments.

    Returns
    -------
    _Query | Failure
        The effective scope or an input error.
    """
    logs = command == "logs.get"
    limit = values.get("limit", 100 if logs else 20)
    if type(limit) is not int or limit < 1:
        return _INVALID
    if not logs and limit > _LIST_MAX:
        return _INVALID
    controls = {"limit", "cursor", "json", "no_input"}
    filters = {k: v for k, v in values.items() if k not in controls}
    binding = _digest((command, page.key, filters, limit))
    return _Query(_digest(page.revision), binding, limit, logs, page.anchors)


def _cost(record: object, *, logs: bool) -> int:
    """Charge each complete record once, including a separator.

    Returns
    -------
    int
        Escaped size plus one, at least the log line's UTF-8 size plus one.

    Raises
    ------
    ValueError
        If a log item is not a single line.
    """
    is_line = isinstance(record, str) and "\n" not in record and "\r" not in record
    if logs and not is_line:
        msg = "Expected complete log lines without terminators"
        raise ValueError(msg)
    return wire_size(json.dumps(record, allow_nan=False, separators=(",", ":")))


def _take(page: Page, query: _Query, start: int, budget: int) -> Success | Failure:
    """Scan once and separately consider the final cursor-free envelope.

    Returns
    -------
    Success | Failure
        An advancing prefix, a final page or a bounded rejection.
    """
    records = page.records
    if budget < 0:
        return TOO_LARGE
    if not records:
        return page.result([], None)
    # null becomes a quoted cursor, and false becomes true.
    continuation = budget - len(query.token(start)) + 3
    items: list[object] = []
    fitting = 0
    used = 0
    for index in range(start, min(len(records), start + query.limit)):
        item = records[index]
        used += page.record_cost(item, items, logs=query.logs)
        if used > budget:
            break
        if index + 1 == len(records):
            return page.result([*items, item], None)
        items.append(item)
        if used <= continuation:
            fitting = len(items)
    if not fitting:
        return TOO_LARGE
    return page.result(items[:fitting], query.token(start + fitting))


def select_page(
    page: Page, command: str, values: cabc.Mapping[str, object], request_id: str
) -> Success | Failure:
    """Apply parsed page controls before emitting a response.

    For example, select_page(Page([], "r"), "app.list", {}, "req_0123456789abcdef")
    returns an empty final listing.

    Returns
    -------
    Success | Failure
        A complete page or a classified error.

    Raises
    ------
    ValueError
        A custom request identifier changes the encoded replay budget.

    Notes
    -----
    The producer must authorize access before constructing the page and
    change the revision whenever records, ordering or metadata change.
    Cursor checks establish continuity only. Limits and exit classifications
    belong to this wire projection, outside the domain model.
    Producer errors propagate to the protocol before writing either stream.
    The encoder raises TypeError for a non-serializable record or metadata
    and ValueError for non-finite numbers or circular references. Invalid
    logical log lines also raise ValueError.
    """
    if len(request_id) > _ID_WIDTH or len(json.dumps(request_id)) != _ID_WIDTH:
        msg = "Expected a fixed-width encoded request identifier"
        raise ValueError(msg)
    query = _query(page, command, values)
    if isinstance(query, Failure):
        return query
    start = _cursor_offset(query, values.get("cursor"), len(page.records))
    if isinstance(start, Failure):
        return start
    empty = encode(page.result([], None), command=command, request_id=request_id)
    return _take(page, query, start, WIRE_LIMIT - wire_size(empty))
