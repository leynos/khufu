"""Filesystem reads of the repository's decision records and their indexes.

This is the only module in the decision-record suite that touches the working
tree; the grammar rules stay pure in `tests.decision_records`.
"""

from pathlib import Path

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
        The Markdown texts, or an empty mapping before ``docs/adrs`` exists.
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
        The section body, or the empty string when the heading is absent.
    """
    design = DESIGN.read_text(encoding="utf-8")
    return dr.section_starting_with(design, "18.")


def contents_index() -> str:
    """Return the contents index text.

    Returns
    -------
    str
        The full Markdown of ``docs/contents.md``.
    """
    return CONTENTS.read_text(encoding="utf-8")
