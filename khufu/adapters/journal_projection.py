"""Decode private, bounded journal metadata shared by fences and events."""

import json
import re

from khufu.domain.supervision import valid_invocation

RECORD_LIMIT = 8192
_MAX_COUNTER = 2**64 - 1
METADATA = frozenset({
    "_BOOT_ID",
    "__CURSOR",
    "__SEQNUM_ID",
    "__SEQNUM",
    "__REALTIME_TIMESTAMP",
    "__MONOTONIC_TIMESTAMP",
})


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


def projection(raw: bytes) -> dict[str, str] | None:
    """Parse one private line with all required journal metadata.

    Returns
    -------
    dict[str, str] | None
        Unique text values only, with validated transport metadata.
    """
    if type(raw) is not bytes:
        return None
    if len(raw) > RECORD_LIMIT:
        return None
    line = raw.removesuffix(b"\n")
    if line == raw or b"\n" in line:
        return None
    try:
        event = json.loads(line.decode("utf-8"), object_pairs_hook=_object)
    except ValueError, RecursionError:
        return None
    if not isinstance(event, dict) or not event.keys() >= METADATA:
        return None
    return event if _metadata(event) else None
