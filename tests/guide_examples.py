"""Read the marked, executable examples in the published users' guide."""

import re
import typing as typ
from pathlib import Path

if typ.TYPE_CHECKING:
    import collections.abc as cabc

_GUIDE = Path(__file__).resolve().parents[1] / "docs/users-guide.md"
_MARKER = re.compile(r"<!-- tested-example: ([a-z0-9]+(?:-[a-z0-9]+)*) -->")
_OPEN = re.compile(r"(`{3,}|~{3,})(\w*)")


def _examples(text: str) -> dict[str, tuple[str, str]]:
    """Scan all examples so a later duplicate cannot shadow an earlier one.

    Returns
    -------
    dict[str, tuple[str, str]]
        Identifier to language and source mappings.

    Raises
    ------
    ValueError
        For example, an unmarked opening fence invalidates the document.
    """
    lines = iter(text.splitlines(keepends=True))
    found = {}
    previous = ""
    for line in lines:
        opening = _OPEN.fullmatch(line.strip())
        if opening:
            marker = _MARKER.fullmatch(previous)
            if not marker or marker[1] in found:
                msg = "Missing or duplicate example identifier"
                raise ValueError(msg)
            found[marker[1]] = opening[2], _body(lines, opening[1])
        previous = line.strip()
    return found


def _body(lines: cabc.Iterator[str], fence: str) -> str:
    """Consume one fenced block, retaining original newlines.

    Returns
    -------
    str
        Exact source between fences.

    Raises
    ------
    ValueError
        If the final example has no closing fence.
    """
    body = []
    for line in lines:
        if line.strip() == fence:
            return "".join(body)
        body.append(line)
    msg = "Unterminated example"
    raise ValueError(msg)


def example(identifier: str, language: str, guide: Path = _GUIDE) -> str:
    """Load a published example, for example workspace-v1 in TOML.

    Returns
    -------
    str
        Source for the requested identifier and language.

    Raises
    ------
    ValueError
        If the example is absent or uses another language.
    """
    found = _examples(guide.read_text(encoding="utf-8"))
    if identifier not in found or found[identifier][0] != language:
        msg = "Missing example or incorrect language"
        raise ValueError(msg)
    return found[identifier][1]
