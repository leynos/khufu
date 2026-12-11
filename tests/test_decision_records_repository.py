"""Repository conformance tests for the foundational decision records."""

from pathlib import Path

import pytest

import tests.decision_record_files as files
import tests.decision_records as dr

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
# Remove an ADR's entry when its milestone lands; the strict xfail schedule then
# keeps the document and test changes in the same commit.
_PENDING = {"0004": "EP-M5"}

_ADR_PARAMS = [
    pytest.param(
        number,
        file_name,
        _TOKENS[number],
        marks=(
            [
                pytest.mark.xfail(
                    strict=True,
                    reason=f"ADR {number} lands in {_PENDING[number]}",
                )
            ]
            if number in _PENDING
            else []
        ),
        id=number,
    )
    for number, file_name in files.FILES.items()
]


@pytest.fixture
def adr_files() -> dict[str, str]:
    """Return the decision records keyed by file name.

    Returns
    -------
    dict[str, str]
    """
    return files.read_records()


def test_registry_is_valid(adr_files: dict[str, str]) -> None:
    """Every decision record in the repository satisfies the grammar."""
    violations = dr.registry_violations(adr_files)
    assert not violations, f"registry violations: {violations}"


@pytest.mark.parametrize(("number", "file_name", "tokens"), _ADR_PARAMS)
def test_foundational_adr_is_accepted(
    number: str, file_name: str, tokens: tuple[str, ...]
) -> None:
    """ADR nnnn exists, is Accepted, and names its required identifiers."""
    path = files.ADR_DIR / file_name
    assert path.exists(), f"ADR {number} must exist at docs/adrs/{file_name}"
    text = path.read_text(encoding="utf-8")
    assert dr.record_status(text) is dr.Status.ACCEPTED, (
        f"ADR {number} must be Accepted"
    )
    outcome = dr.section_starting_with(text, "Decision outcome")
    missing = [token for token in tokens if token not in outcome]
    assert not missing, f"ADR {number} decision outcome lacks {missing}"


@pytest.mark.parametrize(("number", "file_name", "_tokens"), _ADR_PARAMS)
def test_adr_is_linked(number: str, file_name: str, _tokens: tuple[str, ...]) -> None:
    """ADR nnnn is linked from design §18 and from the contents index."""
    path = files.ADR_DIR / file_name
    assert path.exists(), f"ADR {number} must exist at docs/adrs/{file_name}"
    link = f"adrs/{file_name}"
    design_section = files.design_adr_section()
    contents = files.contents_index()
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
    monkeypatch.setattr(files, "ADR_DIR", Path("/nonexistent/khufu-adrs"))
    assert files.read_records() == {}, "a missing directory must read as empty"
