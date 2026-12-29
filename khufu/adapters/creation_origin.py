"""Decode a bounded private journal selection without assigning ownership."""

import dataclasses as dc
import re

from khufu.adapters.journal_projection import METADATA, projection
from khufu.domain.supervision import valid_invocation

_MAX_UID = 2**32 - 2
_MAX_UNIT = 255
_MAX_EXECUTABLE = 4096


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
    if type(expected.executable) is not str or type(expected.container) is not str:
        return False
    return all((
        valid_worker(expected.uid, expected.unit, expected.invocation),
        len(expected.executable) <= _MAX_EXECUTABLE,
        re.fullmatch(
            r"(?:/[a-zA-Z0-9_+-][a-zA-Z0-9_.+-]*)*/podman", expected.executable
        ),
        re.fullmatch(r"[a-f0-9]{64}", expected.container),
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
    return event == fields | {k: event[k] for k in METADATA}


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
    event = projection(raw)
    return event is not None and _matches(event, expected)


def valid_worker(uid: int, unit: str, invocation: str) -> bool:
    """Validate the independently supplied worker before selecting its journal.

    Returns
    -------
    bool
        True for a non-root identity with an explicit service and invocation.
    """
    if type(uid) is not int or type(unit) is not str:
        return False
    return all((
        0 < uid <= _MAX_UID,
        len(unit) <= _MAX_UNIT,
        re.fullmatch(r"[a-zA-Z0-9_@.-]+\.service", unit),
        type(invocation) is str and valid_invocation(invocation),
    ))
