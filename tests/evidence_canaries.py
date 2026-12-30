"""Check decoded evidence streams without copying secrets into failure output."""

import typing as typ

from tests.diagnostic_reports import variants

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    import io

_REQUIRED = ("stdout", "stderr", "plan", "ledger", "logs", "bundle")
_CHUNK = 4096


def _inspect(stream: io.Reader[bytes], forms: tuple[bytes, ...]) -> tuple[bool, bool]:
    """Retain exactly enough prior bytes to catch a match spanning two reads.

    Returns
    -------
    tuple[bool, bool]
        For example, an empty file returns (False, False) for data and match.
    """
    overlap = max(map(len, forms)) - 1
    suffix = b""
    populated = False
    while block := stream.read(_CHUNK):
        populated = True
        window = suffix + block
        if any(form in window for form in forms):
            return True, True
        suffix = window[-overlap:] if overlap else b""
    return populated, False


def scan(
    marker: str, captures: cabc.Mapping[str, cabc.Sequence[io.Reader[bytes]]]
) -> str | None:
    """Scan all six named channels with independent state per file.

    Returns
    -------
    str | None
        For example, a leak in a journal file returns only "ledger".
        A clean complete scan returns None.

    Raises
    ------
    ValueError
        On an invalid marker or incomplete capture.
    """
    if not marker or set(captures) != set(_REQUIRED):
        message = "invalid capture inventory"
        raise ValueError(message)
    forms = tuple(item.encode() for item in variants(marker))
    for surface in _REQUIRED:
        has_data = False
        for stream in captures[surface]:
            populated, leaked = _inspect(stream, forms)
            if leaked:
                return surface
            has_data |= populated
        missing_content = not has_data and surface != "stderr"
        if not captures[surface] or missing_content:
            message = "missing capture"
            raise ValueError(message)
    return None
