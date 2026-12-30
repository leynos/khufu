"""Recognize one complete, bounded kubectl loopback startup frame."""

import re

_LIMIT = 64
_FRAME = re.compile(
    rb"Forwarding from 127\.0\.0\.1:([1-9][0-9]{0,4}) -> ([1-9][0-9]{0,4})\n"
)


def announcement(chunks: tuple[bytes, ...]) -> tuple[int, int] | None:
    """Parse only the worker's bounded startup frame, independent of read splits.

    Returns
    -------
    tuple[int, int] | None
        For example, a complete line ending in :30001 -> 8080 yields
        (30001, 8080). Partial and ambiguous frames yield no evidence.
    """
    if len(chunks) > _LIMIT or sum(map(len, chunks)) > _LIMIT:
        return None
    match = _FRAME.fullmatch(b"".join(chunks))
    if match is None:
        return None
    return int(match[1]), int(match[2])
