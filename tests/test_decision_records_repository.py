"""Repository conformance tests and shared file reads for the decision records."""

from pathlib import Path

import pytest

import tests.decision_records as dr

ROOT = Path(__file__).resolve().parents[1]
ADR_DIR = ROOT / "docs" / "adrs"
DESIGN = ROOT / "docs" / "khufu-design.md"
CONTENTS = ROOT / "docs" / "contents.md"

FILES = {
    "0001": "adr-0001-implementation-home.md",
    "0002": "adr-0002-fixed-kind-rootless-substrate.md",
    "0003": "adr-0003-systemd-user-service-supervision.md",
    "0004": "adr-0004-shared-fixture-specifications.md",
}


def read_records() -> dict[str, str]:
    """Return the repository's decision records keyed by file name.

    Returns
    -------
    dict[str, str]
    """
    if not ADR_DIR.is_dir():
        return {}
    return {
        path.name: path.read_text(encoding="utf-8")
        for path in sorted(ADR_DIR.glob("*.md"))
    }


def design_adr_section() -> str:
    """Return the design's ADR-candidate section body.

    Returns
    -------
    str
    """
    design = DESIGN.read_text(encoding="utf-8")
    return dr.section_starting_with(design, "18.")


def contents_index() -> str:
    """Return the contents index text.

    Returns
    -------
    str
    """
    return CONTENTS.read_text(encoding="utf-8")


_TOKENS = {
    "0001": (
        "leynos/khufu",
        "leynos/nile-valley",
        "validation-estate.toml",
        "khufu-cli",
        "SHA-256",
    ),
    "0002": ("--provider", "--engine", "k3d", "Docker", "rootful"),
    "0003": ("systemd-run --user", "InvocationID", "linger", "doctor"),
    "0004": ("leynos/nile-valley", "platform.lock.toml", "digest"),
}
_ADR_PARAMS = [
    pytest.param(number, file_name, _TOKENS[number], id=number)
    for number, file_name in FILES.items()
]


@pytest.fixture
def adr_files() -> dict[str, str]:
    """Return the decision records keyed by file name.

    Returns
    -------
    dict[str, str]
    """
    return read_records()


def test_registry_is_valid(adr_files: dict[str, str]) -> None:
    """Every decision record in the repository satisfies the grammar."""
    violations = dr.registry_violations(adr_files)
    assert not violations, f"registry violations: {violations}"


@pytest.mark.parametrize(("number", "file_name", "tokens"), _ADR_PARAMS)
def test_foundational_adr_is_accepted(
    number: str, file_name: str, tokens: tuple[str, ...]
) -> None:
    """ADR nnnn exists, is Accepted, and names its required identifiers."""
    path = ADR_DIR / file_name
    assert path.exists(), f"ADR {number} must exist at docs/adrs/{file_name}"
    text = path.read_text(encoding="utf-8")
    assert dr.record_status(text) is dr.Status.ACCEPTED, number
    outcome = dr.section_starting_with(text, "Decision outcome")
    missing = [token for token in tokens if token not in outcome]
    assert not missing, f"ADR {number} decision outcome lacks {missing}"


@pytest.mark.parametrize(("number", "file_name", "_tokens"), _ADR_PARAMS)
def test_adr_is_linked(number: str, file_name: str, _tokens: tuple[str, ...]) -> None:
    """ADR nnnn is linked from design §18 and from the contents index."""
    path = ADR_DIR / file_name
    assert path.exists(), f"ADR {number} must exist at docs/adrs/{file_name}"
    link = f"](adrs/{file_name})"
    design_section = design_adr_section()
    contents = contents_index()
    missing = [
        name
        for name, text in (("design §18", design_section), ("contents", contents))
        if link not in text
    ]
    assert not missing, f"ADR {number} is not linked from {missing}"


def test_a_missing_adr_directory_reads_as_empty(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A checkout without docs/adrs has an empty registry."""
    monkeypatch.setitem(globals(), "ADR_DIR", Path("/nonexistent/khufu-adrs"))
    assert read_records() == {}, "a missing directory must read as empty"
