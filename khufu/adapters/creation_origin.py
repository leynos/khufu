"""Decode a bounded private journal selection without assigning ownership."""

import dataclasses as dc
import json
import re

from khufu.domain.supervision import valid_invocation

_LIMIT = 8192
_MAX_UID = 2**32 - 2
_MAX_COUNTER = 2**64 - 1
_MAX_UNIT = 255
_MAX_EXECUTABLE = 4096
_METADATA = frozenset({
    "_BOOT_ID",
    "__CURSOR",
    "__SEQNUM_ID",
    "__SEQNUM",
    "__REALTIME_TIMESTAMP",
    "__MONOTONIC_TIMESTAMP",
})


@dc.dataclass(frozen=True, slots=True)
class Expected:
    """Independent worker, executable and inspected container bindings."""

    uid: int
    unit: str
    invocation: str
    executable: str
    container: str


def _valid(expected: Expected) -> bool:
    """Require the full expected identifiers before comparing the projection.

    Returns
    -------
    bool
        Whether a binding is well formed, independently of any journal data.
    """
    if type(expected.uid) is not int or not 0 < expected.uid <= _MAX_UID:
        return False
    if not all(
        type(v) is str
        for v in (
            expected.unit,
            expected.invocation,
            expected.executable,
            expected.container,
        )
    ):
        return False
    return all((
        len(expected.unit) <= _MAX_UNIT,
        re.fullmatch(r"[a-zA-Z0-9_@.-]+\.service", expected.unit),
        len(expected.executable) <= _MAX_EXECUTABLE,
        re.fullmatch(
            r"(?:/[a-zA-Z0-9_+-][a-zA-Z0-9_.+-]*)*/podman", expected.executable
        ),
        valid_invocation(expected.invocation),
        re.fullmatch(r"[a-f0-9]{64}", expected.container),
    ))


def _object(pairs: list[tuple[str, object]]) -> dict[str, str]:
    """Reject duplicate keys and journal arrays, including binary field values.

    Returns
    -------
    dict[str,str]
        Unique text fields only.

    Raises
    ------
    ValueError
        If any key is repeated or any value is not text.
    """
    result: dict[str, str] = {}
    for key, value in pairs:
        if key in result or not isinstance(value, str):
            raise ValueError
        result[key] = value
    return result


def _metadata(event: dict[str, str]) -> bool:
    """Check journalctl metadata syntax without interpreting opaque cursors.

    Returns
    -------
    bool
        Whether this complete metadata shape is supported.
    """
    for field in ("__SEQNUM", "__MONOTONIC_TIMESTAMP", "__REALTIME_TIMESTAMP"):
        text = event[field]
        if not re.fullmatch(r"[0-9]{1,20}", text) or int(text) > _MAX_COUNTER:
            return False
    return all((
        valid_invocation(event["_BOOT_ID"]),
        valid_invocation(event["__SEQNUM_ID"]),
        re.fullmatch(r"[!-~]{1,1024}", event["__CURSOR"]),
    ))


def _matches(event: dict[str, str], expected: Expected) -> bool:
    """Require exact trusted process metadata and Podman create fields.

    Returns
    -------
    bool
        True only if neither omissions nor unexpected payload fields exist.
    """
    fields = {
        "_UID": str(expected.uid),
        "_EXE": expected.executable,
        "_SYSTEMD_USER_UNIT": expected.unit,
        "_SYSTEMD_INVOCATION_ID": expected.invocation,
        "PODMAN_EVENT": "create",
        "PODMAN_TYPE": "container",
        "PODMAN_ID": expected.container,
    }
    if event.keys() != fields.keys() | _METADATA:
        return False
    return _metadata(event) and all(event[k] == v for k, v in fields.items())


def matches_create(raw: bytes, expected: Expected, *, complete: bool) -> bool:
    """Match one terminated JSON line from an independently verified window.

    The private reader owns cursor continuity and transport completeness.
    This decoder never establishes prior absence or creates a domain Origin.

    Returns
    -------
    bool
        For example, even one exact match returns False if complete is False.
    """
    if complete is not True or type(expected) is not Expected:
        return False
    if not _valid(expected):
        return False
    return _decode(raw, expected)


def _decode(raw: bytes, expected: Expected) -> bool:
    """Decode precisely one line, refusing any unconsumed bytes.

    Returns
    -------
    bool
        Whether a complete private selection matches the worker.
    """
    if type(raw) is not bytes:
        return False
    if len(raw) > _LIMIT:
        return False
    line, separator, extra = raw.partition(b"\n")
    if not separator or extra:
        return False
    try:
        event = json.loads(line.decode("utf-8"), object_pairs_hook=_object)
    except ValueError, RecursionError:
        return False
    return isinstance(event, dict) and _matches(event, expected)
