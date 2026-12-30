"""Collect bounded observations before the owning worker requests cleanup."""

import dataclasses as dc
import enum
import json
import re
import typing as typ

from khufu.application.diagnostics import Event, serialize
from khufu.domain.ledger import Digest
from khufu.schemas.bounds import WIRE_LIMIT, Page
from khufu.schemas.envelope import Success

if typ.TYPE_CHECKING:
    import collections.abc as cabc

_MAX_SOURCES = 64
_MAX_LINES = 100
_MAX_LINE = 1024
_PUBLIC_NAME = re.compile(r"[a-z0-9][a-z0-9.-]{0,252}")
_KIND = re.compile(r"[A-Za-z][A-Za-z0-9]{0,62}")


class Channel(enum.StrEnum):
    """Distinguish source classes and the two container generations."""

    MANIFEST = "manifest"
    CURRENT = "current"
    PREVIOUS = "previous"
    EVENT = "Event"
    JOB = "Job"
    POD = "Pod"


@dc.dataclass(frozen=True, slots=True)
class Source:
    """An authenticated selection within the worker's fixed target scope."""

    channel: Channel
    name: str


@dc.dataclass(frozen=True, slots=True)
class Capture:
    """Immutable public observations and whether all selections were retained."""

    entries: tuple[bytes, ...]
    complete: bool

    @property
    def encoded(self) -> bytes:
        """Bind incomplete status to durable bytes and cursor identity.

        Returns
        -------
        bytes
            A JSON object with the retained record prefix.
        """
        state = b"true" if self.complete else b"false"
        return (
            b'{"complete":' + state + b',"records":[' + b",".join(self.entries) + b"]}"
        )

    def log_lines(self) -> tuple[str, ...]:
        """Keep a single line per cursor position with its generation and source.

        Returns
        -------
        tuple[str, ...]
            Lines in acquisition order, excluding non-log records.
        """
        records = json.loads(self.encoded)["records"]
        return tuple(
            f"{item['channel']} {item['name']}: {line}"
            for item in records
            for line in item.get("lines", ())
        )

    def logs(self) -> Page:
        """Expose current and prior container lines through shared pagination.

        Returns
        -------
        Page
            For example, a previous generation uses the previous prefix.
        """
        return Page(
            self.log_lines(),
            Digest.of(self.encoded).value.hex(),
            key="lines",
            metadata=Success({"complete": self.complete}),
        )


def _resource(source: Source, raw: bytes) -> dict[str, object]:
    """Project one selected JSON object without copying sensitive payloads.

    Returns
    -------
    dict
        Public kind and the selected status fields.

    Raises
    ------
    ValueError
        A resource identity does not match the selection.
    """
    document = json.loads(raw.decode())
    kind = document["kind"]
    if document["metadata"]["name"] != source.name or not _KIND.fullmatch(kind):
        message = "Invalid resource identity"
        raise ValueError(message)
    if source.channel not in {Channel.MANIFEST, kind}:
        message = "Unexpected resource kind"
        raise ValueError(message)
    record: dict[str, object] = {"kind": kind}
    if source.channel != Channel.MANIFEST:
        record.update(_status(source.channel, document))
    return record


def _status(channel: Channel, document: dict) -> dict[str, object]:
    """Retain status facts without free-form annotations or embedded messages.

    Returns
    -------
    dict
        For example, the number of failed Job attempts.

    Raises
    ------
    ValueError
        A selected field has an invalid shape.
    """
    if channel is Channel.JOB:
        return _job_counts(document["status"])
    fields = (
        {"phase": document["status"]["phase"]}
        if channel is Channel.POD
        else {"type": document["type"], "reason": document["reason"]}
    )
    if not all(_KIND.fullmatch(item) for item in fields.values()):
        message = "Invalid status"
        raise ValueError(message)
    return fields


def _job_counts(status: dict) -> dict[str, object]:
    """Project Kubernetes Job counters without arbitrary status details.

    Returns
    -------
    dict
        Absent counters default to zero.

    Raises
    ------
    ValueError
        A counter is negative or not an integer.
    """
    counts = {key: status.get(key, 0) for key in ("active", "succeeded", "failed")}
    if not all(type(n) is int and n >= 0 for n in counts.values()):
        message = "Invalid job counters"
        raise ValueError(message)
    return counts


def _logs(raw: bytes, credentials: tuple[str, ...]) -> dict[str, object]:
    """Redact complete content before applying line and character limits.

    Returns
    -------
    dict
        Bounded lines with an explicit truncation indicator.
    """
    clean = json.loads(serialize(Event(raw.decode(), {}), credentials))["message"]
    lines = clean.splitlines()
    kept = [line[:_MAX_LINE] for line in lines[:_MAX_LINES]]
    return {"lines": kept, "truncated": kept != lines}


def _project(
    source: Source, raw: bytes, credentials: tuple[str, ...]
) -> dict[str, object]:
    """Apply the matching parser before serializing public fields.

    Returns
    -------
    dict
        Scrubbed lines or structured resource observations.
    """
    if source.channel in {Channel.CURRENT, Channel.PREVIOUS}:
        return _logs(raw, credentials)
    event = Event("", _resource(source, raw))
    return json.loads(serialize(event, credentials))["fields"]


def _read(
    source: Source,
    read: cabc.Callable[[Source], bytes | None],
    credentials: tuple[str, ...],
) -> dict[str, object]:
    """Isolate a failed observation without exporting transport text.

    Returns
    -------
    dict
        A closed projection or an explicit unavailable record.
    """
    identity = serialize(Event(source.name, {}), credentials)
    base: dict[str, object] = {
        "channel": source.channel.value,
        "name": json.loads(identity)["message"],
    }
    try:
        raw = read(source)
        if raw is None or len(raw) > WIRE_LIMIT:
            return {**base, "unavailable": True}
        fields = _project(source, raw, credentials)
    except OSError, ValueError, TypeError, KeyError, AttributeError, RecursionError:
        return {**base, "unavailable": True}
    return {**base, **fields}


def collect(
    sources: tuple[Source, ...],
    read: cabc.Callable[[Source], bytes | None],
    credentials: tuple[str, ...],
) -> Capture:
    """Collect a bounded snapshot before handing control to cleanup.

    Returns
    -------
    Capture
        For example, a missing previous log makes the snapshot incomplete.

    Raises
    ------
    ValueError
        A selection is missing or not a valid public resource name.
    """
    selected = sources[:_MAX_SOURCES]
    if not selected or not all(_PUBLIC_NAME.fullmatch(s.name) for s in selected):
        message = "Invalid evidence selection"
        raise ValueError(message)
    complete = len(selected) == len(sources)
    records = (_read(source, read, credentials) for source in selected)
    return _pack(records, complete=complete)


def _pack(records: cabc.Iterable[dict[str, object]], *, complete: bool) -> Capture:
    """Charge encoded bytes and retain only complete records.

    Returns
    -------
    Capture
        An incomplete prefix when a record would overflow.
    """
    parts: list[bytes] = []
    size = len(Capture((), complete=False).encoded)
    for record in records:
        encoded = json.dumps(record, sort_keys=True, separators=(",", ":")).encode()
        size += len(encoded) + int(bool(parts))
        if size > WIRE_LIMIT:
            complete = False
            break
        if any((record.get("unavailable"), record.get("truncated"))):
            complete = False
        parts.append(encoded)
    return Capture(tuple(parts), complete)


def preserve(capture: Capture, store: cabc.Callable[[bytes], Digest]) -> Digest | None:
    """Store partial evidence too, but never accept it as a complete receipt.

    Returns
    -------
    Digest | None
        For example, an incomplete collection returns no release receipt.
        The worker must independently verify ownership before cleanup.
    """
    actual = store(capture.encoded)
    expected = Digest.of(capture.encoded)
    return expected if capture.complete and actual == expected else None
