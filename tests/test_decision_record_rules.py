"""Unit tests for the decision-record grammar rules."""

import dataclasses as dc

import hypothesis as hyp
import hypothesis.strategies as st
import pytest

import tests.decision_records as dr

_FILE = "adr-0099-example.md"


@dc.dataclass(frozen=True, slots=True)
class RecordSpec:
    """The adjustable axes of a test decision record."""

    number: int = 99
    title: str = "Example"
    status: str = "Accepted (2026-01-02): Example decision."
    date: str = "2026-01-02"
    decision_outcome: bool = True
    date_before_status: bool = False
    fenced_block: str | None = None


_DEFAULT_SPEC = RecordSpec()


def record_text(spec: RecordSpec = _DEFAULT_SPEC) -> str:
    """Build a decision-record text from *spec*.

    Returns
    -------
    str
    """
    status_section = ["## Status", "", spec.status, ""]
    date_section = ["## Date", "", spec.date, ""]
    context_section = ["## Context and problem statement", "", "A problem.", ""]
    lines = [
        f"# Architectural decision record (ADR) {spec.number:04d}: {spec.title}",
        "",
    ]
    if spec.fenced_block is not None:
        lines.extend([spec.fenced_block, ""])
    ordered = (
        [date_section, status_section, context_section]
        if spec.date_before_status
        else [status_section, date_section, context_section]
    )
    for section in ordered:
        lines.extend(section)
    if spec.decision_outcome:
        lines.extend(["## Decision outcome", "", "The decision.", ""])
    return "\n".join(lines)


FILE_NAME_REJECTIONS = [
    "adr-1-x.md",
    "adr-001-x.md",
    "adr-0001-X.md",
    "adr-0001-a--b.md",
    "ADR-0001-a.md",
    "adr-0001-.md",
    "adr-00001-a.md",
]

SLUG_EXAMPLES = [
    ("Implementation home", "implementation-home"),
    ("Fixed kind rootless substrate", "fixed-kind-rootless-substrate"),
    ("Systemd user service supervision", "systemd-user-service-supervision"),
    ("Shared fixture specifications", "shared-fixture-specifications"),
    ("Café", "cafe"),
]

# (identifier, text, expected violations); the identifier becomes the test id.
RECORD_ROWS = [
    (
        "proposed",
        record_text(RecordSpec(status="Proposed", decision_outcome=False)),
        frozenset(),
    ),
    ("superseded", record_text(RecordSpec(status="Superseded")), frozenset()),
    ("deprecated", record_text(RecordSpec(status="Deprecated")), frozenset()),
    ("accepted", record_text(), frozenset()),
    (
        "accepted-without-date",
        record_text(RecordSpec(status="Accepted")),
        frozenset({"accepted-without-date"}),
    ),
    (
        "accepted-without-summary",
        record_text(RecordSpec(status="Accepted (2026-01-02)")),
        frozenset({"accepted-without-summary"}),
    ),
    (
        "accepted-empty-summary",
        record_text(RecordSpec(status="Accepted (2026-01-02):")),
        frozenset({"accepted-without-summary"}),
    ),
    (
        "unknown-status",
        record_text(RecordSpec(status="Ratified")),
        frozenset({"unknown-status"}),
    ),
    ("empty-status", record_text(RecordSpec(status="")), frozenset({"unknown-status"})),
    (
        "amendment-banner",
        record_text(
            RecordSpec(
                status=(
                    "Accepted (2026-01-02): Example decision.\n"
                    "Amended by ADR-0002 (2026-02-03)"
                )
            )
        ),
        frozenset(),
    ),
    ("date-with-period", record_text(RecordSpec(date="2026-01-02.")), frozenset()),
    (
        "impossible-date",
        record_text(RecordSpec(date="2026-13-40")),
        frozenset({"bad-date"}),
    ),
    (
        "unpadded-date",
        record_text(RecordSpec(date="2026-1-2")),
        frozenset({"bad-date"}),
    ),
    (
        "prose-date",
        record_text(RecordSpec(date="2 January 2026")),
        frozenset({"bad-date"}),
    ),
    (
        "impossible-status-date",
        record_text(RecordSpec(status="Accepted (2026-13-40): Example.")),
        frozenset({"bad-date"}),
    ),
    (
        "title-slug-mismatch",
        record_text(RecordSpec(title="Something else")),
        frozenset({"title-slug-mismatch"}),
    ),
    (
        "title-number-mismatch",
        record_text(RecordSpec(number=98)),
        frozenset({"title-slug-mismatch"}),
    ),
    ("missing-title", record_text(RecordSpec(title="")), frozenset({"missing-title"})),
    (
        "heading-order",
        record_text(RecordSpec(date_before_status=True)),
        frozenset({"heading-order"}),
    ),
    (
        "status-heading-suffix",
        record_text().replace("## Status", "## Status extra"),
        frozenset({"heading-order"}),
    ),
    (
        "date-heading-suffix",
        record_text().replace("## Date", "## Date extra"),
        frozenset({"heading-order"}),
    ),
    (
        "context-heading-suffix",
        record_text().replace(
            "## Context and problem statement",
            "## Context and problem statement extra",
        ),
        frozenset({"heading-order"}),
    ),
    (
        "decision-outcome-heading-suffix",
        record_text().replace("## Decision outcome", "## Decision outcome extra"),
        frozenset({"missing-decision-outcome"}),
    ),
    (
        "missing-decision-outcome",
        record_text(RecordSpec(decision_outcome=False)),
        frozenset({"missing-decision-outcome"}),
    ),
    (
        "backtick-fence",
        record_text(RecordSpec(fenced_block="```\n## Status\n\nRatified\n```")),
        frozenset(),
    ),
    (
        "tilde-fence",
        record_text(RecordSpec(fenced_block="~~~\n## Status\n\nRatified\n~~~")),
        frozenset(),
    ),
    (
        "long-fence",
        record_text(
            RecordSpec(fenced_block="````\n```\n## Status\n\nRatified\n```\n````")
        ),
        frozenset(),
    ),
]

ROW_IDS = [identifier for identifier, _, _ in RECORD_ROWS]
ROW_VALUES = [(_FILE, text, expected) for _, text, expected in RECORD_ROWS]


@hyp.given(
    number=st.integers(min_value=0, max_value=9999),
    slug=st.from_regex(r"[a-z0-9]+(-[a-z0-9]+)*", fullmatch=True),
)
def test_file_name_round_trip(number: int, slug: str) -> None:
    """A constructed file name parses back to the number and slug."""
    file_name = f"adr-{number:04d}-{slug}.md"
    assert dr.parse_file_name(file_name) == (number, slug), file_name


@pytest.mark.parametrize("file_name", FILE_NAME_REJECTIONS)
def test_file_name_rejections(file_name: str) -> None:
    """A malformed file name is rejected."""
    assert dr.parse_file_name(file_name) is None, f"{file_name} must be rejected"


def test_fenced_content_stays_in_a_section_body() -> None:
    """A fenced block inside a section remains in that section's text."""
    text = "## Decision outcome\n\n```sh\nkhufu run\n```\n"
    body = dr.section_starting_with(text, "Decision outcome")
    assert "khufu run" in body, "fenced content must stay in the section"


def test_status_after_a_fenced_block_is_read() -> None:
    """A fenced block before the status word does not hide the status."""
    text = "## Status\n\n```text\nignored\n```\n\nAccepted (2026-12-11).\n"
    assert dr.record_status(text) is dr.Status.ACCEPTED, "status must follow fences"


@hyp.given(st.text())
@hyp.example("")
@hyp.example("Café")
@hyp.example("!!!")
def test_slugify_is_idempotent_and_parseable(title: str) -> None:
    """A slug is empty or parseable, and slugifying it again changes nothing."""
    slug = dr.slugify(title)
    assert dr.slugify(slug) == slug, f"slugify is not idempotent for {slug!r}"
    if slug:
        candidate = f"adr-0001-{slug}.md"
        assert dr.parse_file_name(candidate) == (1, slug), candidate


@pytest.mark.parametrize(("title", "expected"), SLUG_EXAMPLES)
def test_slugify_examples(title: str, expected: str) -> None:
    """Titles from the roadmap and accented text slug as the style guide says."""
    assert dr.slugify(title) == expected, f"{title!r} slugged to {dr.slugify(title)!r}"


@pytest.mark.parametrize(
    ("status_word", "expected"),
    [
        ("Proposed", dr.Status.PROPOSED),
        ("Superseded", dr.Status.SUPERSEDED),
        ("Deprecated", dr.Status.DEPRECATED),
        ("Accepted (2026-01-02): Example.", dr.Status.ACCEPTED),
        ("Ratified", None),
    ],
)
def test_record_status(status_word: str, expected: dr.Status | None) -> None:
    """Each known status word maps to its member; an unknown word maps to None."""
    assert dr.record_status(record_text(RecordSpec(status=status_word))) is expected, (
        status_word
    )


@pytest.mark.parametrize(("file_name", "text", "expected"), ROW_VALUES, ids=ROW_IDS)
def test_record_violations(file_name: str, text: str, expected: frozenset[str]) -> None:
    """Each malformed class yields exactly its named violation."""
    assert dr.record_violations(file_name, text) == expected, file_name


def _registry(number: int, *, duplicate: bool) -> dict[str, str]:
    """Return a two-record registry, optionally sharing one number.

    Returns
    -------
    dict[str, str]
    """
    return {
        f"adr-{value:04d}-{label}.md": record_text(
            RecordSpec(number=value, title=label.title())
        )
        for value, label in (
            (number, "first"),
            (number if duplicate else number + 1, "second"),
        )
    }


def test_registry_reports_duplicates_only() -> None:
    """A shared number is reported, while distinct numbers are accepted."""
    duplicated = _registry(7, duplicate=True)
    violations = dr.registry_violations(duplicated)
    assert {item.file_name for item in violations} == set(duplicated), violations
    assert not dr.registry_violations(_registry(7, duplicate=False)), "false positive"


def test_empty_record_reports_missing_title_and_heading_order() -> None:
    """An empty document lacks a title and the required heading order."""
    expected = {"missing-title", "heading-order"}
    assert dr.record_violations("adr-0099-example.md", "") == expected, expected


def test_first_heading_below_title_level_is_missing_title() -> None:
    """A level-two first heading is not a title."""
    text = "## Status\n\nAccepted (2026-01-02): Example.\n"
    expected = {"missing-title", "heading-order", "missing-decision-outcome"}
    assert dr.record_violations("adr-0099-example.md", text) == expected, text


def test_bad_file_name_is_reported() -> None:
    """A malformed file name is reported by the record rules."""
    violations = dr.record_violations("adr-1-x.md", record_text())
    assert violations == frozenset({"bad-file-name"}), violations
