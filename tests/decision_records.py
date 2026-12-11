"""Pure rules for the repository's architectural decision records.

The module owns the ADR grammar set by `docs/documentation-style-guide.md`:
file names, titles, heading order, status, and dates. It has no filesystem
access. Violations are stable kebab-case codes.
"""

import collections
import dataclasses as dc
import datetime as dt
import enum
import re
import unicodedata

_FILE_NAME_PATTERN = re.compile(
    r"adr-(?P<number>\d{4})-(?P<slug>[a-z0-9]+(?:-[a-z0-9]+)*)\.md"
)
_TITLE_PATTERN = re.compile(
    r"Architectural decision record \(ADR\) (?P<number>\d{4}): (?P<title>.+)"
)
_HEADING_PATTERN = re.compile(r"(?P<hashes>#{1,6})\s+(?P<text>.*)")
_FENCE_PATTERN = re.compile(r" {0,3}(?P<fence>`{3,}|~{3,})(?P<info>.*)")
_DATE_PATTERN = re.compile(r"(?P<date>\d{4}-\d{2}-\d{2})\.?")
_STATUS_DATE_PATTERN = re.compile(r"\((?P<date>\d{4}-\d{2}-\d{2})\)")
_ACCEPTED_TAIL_PATTERN = re.compile(r"(?::|\.) (?P<summary>.*\S.*)")
_REQUIRED_HEADINGS = ("Status", "Date", "Context and problem statement")
_TITLE_LEVEL, _SECTION_LEVEL, _MAX_HEADING_INDENT = 1, 2, 3


class Status(enum.StrEnum):
    """The status words an ADR may use."""

    PROPOSED = "Proposed"
    ACCEPTED = "Accepted"
    SUPERSEDED = "Superseded"
    DEPRECATED = "Deprecated"


_STATUS_BY_WORD = {member.value: member for member in Status}


@dc.dataclass(frozen=True, slots=True)
class Violation:
    """One rule broken by one decision record."""

    file_name: str
    code: str


def parse_file_name(file_name: str) -> tuple[int, str] | None:
    """Parse an ADR file name into its number and title slug.

    Returns
    -------
    tuple[int, str] | None

    Examples
    --------
    >>> parse_file_name("adr-0001-example.md")
    (1, 'example')
    >>> parse_file_name("adr-001-short.md") is None
    True
    """
    match = _FILE_NAME_PATTERN.fullmatch(file_name)
    if match is None:
        return None
    return int(match["number"]), match["slug"]


def slugify(title: str) -> str:
    """Render a title as the slug the style guide requires.

    Returns
    -------
    str

    Examples
    --------
    >>> slugify("Café & Bar")
    'cafe-bar'
    """
    decomposed = unicodedata.normalize("NFKD", title)
    ascii_text = decomposed.encode("ascii", "ignore").decode("ascii")
    return re.sub(r"[^a-z0-9]+", "-", ascii_text.lower()).strip("-")


def _visible_lines(text: str) -> list[tuple[int, str]]:
    """Return ``(original index, line)`` for lines outside fenced code.

    Returns
    -------
    list[tuple[int, str]]
    """
    visible: list[tuple[int, str]] = []
    fence_char = ""
    fence_length = 0
    for index, line in enumerate(text.splitlines()):
        fence = _FENCE_PATTERN.match(line)
        if fence_char:
            closing = (
                fence is not None
                and fence["fence"][0] == fence_char
                and len(fence["fence"]) >= fence_length
                and not fence["info"].strip()
            )
            if closing:
                fence_char = ""
                fence_length = 0
            continue
        if fence is not None:
            fence_char = fence["fence"][0]
            fence_length = len(fence["fence"])
            continue
        visible.append((index, line))
    return visible


def _headings(
    visible: list[tuple[int, str]],
) -> tuple[tuple[int, int, str], ...]:
    """Return ``(visible position, level, text)`` for headings outside fences.

    Returns
    -------
    tuple[tuple[int, int, str], ...]
    """
    positions: list[tuple[int, int, str]] = []
    for position, (_, line) in enumerate(visible):
        stripped = line.lstrip(" ")
        if len(line) - len(stripped) > _MAX_HEADING_INDENT:
            continue
        heading = _HEADING_PATTERN.fullmatch(stripped)
        if heading is not None:
            positions.append((
                position,
                len(heading["hashes"]),
                heading["text"].strip(),
            ))
    return tuple(positions)


def _title(text: str) -> tuple[int, str] | None:
    """Return the number and title from the first heading, when it matches.

    Returns
    -------
    tuple[int, str] | None
    """
    headings = _headings(_visible_lines(text))
    if not headings:
        return None
    _, level, heading_text = headings[0]
    if level != _TITLE_LEVEL:
        return None
    match = _TITLE_PATTERN.fullmatch(heading_text)
    if match is None:
        return None
    return int(match["number"]), match["title"].strip()


def level_two_sections(text: str) -> dict[str, str]:
    """Map each level-two heading to the text that follows it.

    Third-level subsections and fenced code stay inside their parent, and
    headings inside fenced code blocks are ignored.

    Returns
    -------
    dict[str, str]
    """
    visible = _visible_lines(text)
    headings = _headings(visible)
    original = text.splitlines()
    sections: dict[str, str] = {}
    for position, (start, level, heading_text) in enumerate(headings):
        if level != _SECTION_LEVEL:
            continue
        end = next(
            (
                later
                for later, later_level, _ in headings[position + 1 :]
                if later_level == _SECTION_LEVEL
            ),
            len(visible),
        )
        first = visible[start][0] + 1
        last = visible[end][0] if end < len(visible) else len(original)
        sections.setdefault(heading_text, "\n".join(original[first:last]))
    return sections


def section_starting_with(text: str, prefix: str) -> str:
    """Return the first level-two section whose heading starts with *prefix*.

    Returns
    -------
    str
    """
    for heading, body in level_two_sections(text).items():
        if heading.startswith(prefix):
            return body
    return ""


def _first_non_blank(body: str) -> str:
    """Return the first non-blank line outside fences in a section body.

    Returns
    -------
    str
    """
    return next(
        (line.strip() for _, line in _visible_lines(body) if line.strip()),
        "",
    )


def _status_from_body(body: str | None) -> Status | None:
    """Return the status named by a Status section body.

    Returns
    -------
    Status | None
    """
    words = [] if body is None else _first_non_blank(body).split(maxsplit=1)
    if not words:
        return None
    return _STATUS_BY_WORD.get(words[0])


def record_status(text: str) -> Status | None:
    """Return the status a record declares.

    Returns
    -------
    Status | None
    """
    return _status_from_body(level_two_sections(text).get("Status"))


def _is_iso_date(value: str) -> bool:
    """Return whether *value* is a calendar date in ISO format.

    Returns
    -------
    bool
    """
    try:
        dt.date.fromisoformat(value)
    except ValueError:
        return False
    return True


def _accepted_violations(line: str) -> frozenset[str]:
    """Return the violations in an ``Accepted`` status line.

    Returns
    -------
    frozenset[str]
    """
    remainder = line[len(Status.ACCEPTED) :].strip()
    match = _STATUS_DATE_PATTERN.match(remainder)
    if match is None:
        return frozenset({"accepted-without-date"})
    if not _is_iso_date(match["date"]):
        return frozenset({"bad-date"})
    tail = remainder[match.end() :]
    summary = _ACCEPTED_TAIL_PATTERN.fullmatch(tail)
    if summary is None:
        return frozenset({"accepted-without-summary"})
    return frozenset()


def _status_violations(body: str | None) -> frozenset[str]:
    """Return the violations in a Status section body.

    Returns
    -------
    frozenset[str]
    """
    if body is None:
        return frozenset()
    line = _first_non_blank(body)
    status = _status_from_body(body)
    if status is None:
        return frozenset({"unknown-status"})
    if status is not Status.ACCEPTED:
        return frozenset()
    return _accepted_violations(line)


def _date_violations(body: str | None) -> frozenset[str]:
    """Return the violations in a Date section body.

    Returns
    -------
    frozenset[str]
    """
    if body is None:
        return frozenset()
    match = _DATE_PATTERN.fullmatch(_first_non_blank(body))
    if match is None or not _is_iso_date(match["date"]):
        return frozenset({"bad-date"})
    return frozenset()


def _heading_order_is_valid(headings: tuple[tuple[int, int, str], ...]) -> bool:
    """Return whether the first three level-two headings follow the order.

    Returns
    -------
    bool
    """
    level_two = [text for _, level, text in headings if level == _SECTION_LEVEL]
    if len(level_two) < len(_REQUIRED_HEADINGS):
        return False
    return all(
        actual == expected
        for actual, expected in zip(level_two, _REQUIRED_HEADINGS, strict=False)
    )


def _identity_violations(file_name: str, text: str) -> set[str]:
    """Return the file-name and title violations.

    Returns
    -------
    set[str]
    """
    violations: set[str] = set()
    parsed = parse_file_name(file_name)
    if parsed is None:
        violations.add("bad-file-name")
    title = _title(text)
    if title is None:
        violations.add("missing-title")
    elif parsed is not None:
        number, slug = parsed
        if title[0] != number or slugify(title[1]) != slug:
            violations.add("title-slug-mismatch")
    return violations


def record_violations(file_name: str, text: str) -> frozenset[str]:
    """Return every stable violation code one record breaks.

    Returns
    -------
    frozenset[str]
    """
    violations = _identity_violations(file_name, text)
    if not _heading_order_is_valid(_headings(_visible_lines(text))):
        violations.add("heading-order")
    sections = level_two_sections(text)
    status_body = sections.get("Status")
    violations |= _status_violations(status_body)
    violations |= _date_violations(sections.get("Date"))
    if (
        _status_from_body(status_body) is Status.ACCEPTED
        and sections.get("Decision outcome") is None
    ):
        violations.add("missing-decision-outcome")
    return frozenset(violations)


def _duplicate_violations(files: dict[str, str]) -> list[Violation]:
    """Return duplicate-number violations for a registry.

    Returns
    -------
    list[Violation]
    """
    parsed_files = {name: parse_file_name(name) for name in files}
    counts = collections.Counter(
        parsed[0] for parsed in parsed_files.values() if parsed is not None
    )
    return [
        Violation(name, "duplicate-number")
        for name, parsed in parsed_files.items()
        if parsed is not None and counts[parsed[0]] > 1
    ]


def registry_violations(files: dict[str, str]) -> tuple[Violation, ...]:
    """Validate every record in a registry and report duplicate numbers.

    Returns
    -------
    tuple[Violation, ...]
    """
    violations = [
        Violation(file_name, code)
        for file_name, text in files.items()
        for code in record_violations(file_name, text)
    ]
    violations.extend(_duplicate_violations(files))
    return tuple(sorted(violations, key=lambda item: (item.file_name, item.code)))
