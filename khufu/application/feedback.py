"""Constrain and redact local feedback before storage or public display."""

import json
import re
import typing as typ

from khufu.application.diagnostics import Event, serialize
from khufu.ports.profiles import UnsafeStorageError

if typ.TYPE_CHECKING:
    import collections.abc as cabc

LIMIT = 4096


def _references(
    values: cabc.Mapping[str, object], commands: frozenset[str]
) -> dict[str, object]:
    """Accept only a registered command and a syntactically complete job ID.

    Returns
    -------
    dict
        A closed pair of optional references.

    Raises
    ------
    ValueError
        A reference is invalid.
    """
    job = values.get("job")
    command = values.get("command")
    if job is not None and not re.fullmatch(r"job_[0-9a-f]{64}", str(job)):
        message = "Invalid job reference"
        raise ValueError(message)
    if command is not None and command not in commands:
        message = "Unknown command"
        raise ValueError(message)
    return {"job": job, "command": command}


def compose(
    raw: bytes,
    values: cabc.Mapping[str, object],
    commands: frozenset[str],
    credentials: tuple[str, ...] = (),
) -> bytes:
    """Turn a bounded note into the only bytes allowed in local storage.

    Returns
    -------
    bytes
        Canonical local JSON with known credentials and URLs masked.

    Raises
    ------
    ValueError
        The UTF-8 note is empty, oversized or unsuitable for display.
    """
    if len(raw) > LIMIT:
        message = "Feedback too large"
        raise ValueError(message)
    text = raw.decode().strip()
    if not text or not text.isprintable():
        message = "Expected a printable line"
        raise ValueError(message)
    record = _references(values, commands)
    safe = json.loads(serialize(Event(text, {}), credentials))["message"]
    if len(safe.encode()) > LIMIT:
        message = "Redacted note too large"
        raise ValueError(message)
    record["message"] = safe
    return json.dumps(record, sort_keys=True, separators=(",", ":")).encode()


def decode(raw: bytes, commands: frozenset[str]) -> dict[str, object]:
    """Revalidate the complete stored record before displaying it.

    Returns
    -------
    dict
        A canonical record suitable for the response envelope.

    Raises
    ------
    UnsafeStorageError
        The stored bytes are malformed or need further redaction.
    """
    try:
        record = json.loads(raw)
        if compose(record["message"].encode(), record, commands) == raw:
            return record
    except AttributeError, KeyError, TypeError, ValueError, RecursionError:
        raise UnsafeStorageError from None
    raise UnsafeStorageError
