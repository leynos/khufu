"""Verify the eight consumer integration hazard cases.

Check tests/fixtures/baseline/hazards/register.toml against docs/khufu-design.md
fingerprints HZ-P1 to HZ-P5 and docs/roadmap.md. Check coverage, pending status,
source facts and closure requirements. Reject reversed observations. These checks
validate source evidence and assignments only. Application behaviour remains unproved.
"""

import hashlib
import tomllib
import typing as typ
from itertools import combinations
from pathlib import Path

import hypothesis as hp
import pytest
from hypothesis import strategies as st

ROOT = Path(__file__).resolve().parents[1]
REGISTER = ROOT / "tests/fixtures/baseline/hazards/register.toml"
DESIGN = (ROOT / "docs/khufu-design.md").read_text(encoding="utf-8")
ROADMAP = (ROOT / "docs/roadmap.md").read_text(encoding="utf-8")
OBSERVED = "source observation"
REQUIRED = "acceptance requirement"
# Ordered paragraph fingerprints from the design blob shared by #59 and #72.
PARAGRAPHS = {
    "HZ-P1": "10d8eab1ae0fae811357d8cb5f026ca9d8582cdc502d06c8ce2b9d23ce335d6e",
    "HZ-P2": "51e0916866ae19477d7858349138e71a2512fb637e77de20df6bccee149fee3e",
    "HZ-P3": "59b258f93b6e20b1bd58cf43e9860c23a4d7885b88e5027723e69a409c0371b7",
    "HZ-P4": "cae451293fe7344a868ead3f94c67cde78e332595ab4c9fc15180efbb7e0f95e",
    "HZ-P5": "e46aa654c6a0c198fc1bb8caa05f4a7d99bee77729b5b240bec0128bd02787d9",
}
GH = "leynos/ghillie@494d7c8ed4d36cc21a217fc42d71ba30e526c901:"
CB = "leynos/corbusier@613f23b309366302c1a04e9201fc5189c05dad4e:"
KH = "leynos/khufu@94e4bc7228022a4b99dd9786edd25da575908592:"
WI = "leynos/wildside@9f4baf0b192c67f6e08eda4ced686a0fbd65a002:"
OP = "hyperspike/valkey-operator#blob:"
SOURCES = {
    2: WI + "docs/local-k8s-preview-design.md",
    5: CB + "scripts/local_k8s/config.py",
    8: CB + "scripts/local_k8s/valkey.py",
    9: GH + "tests/helm/fixtures/values_local.yaml",
    10: GH + "scripts/local_k8s/valkey.py",
    11: GH + "scripts/local_k8s/deployment.py",
    12: GH + "charts/ghillie/templates/deployment.yaml",
    15: OP + "d7b941e3749144750bbf1047d7eeaca1d2cc06ab:valkey.yaml",
    16: OP + "351d70f5b8a0fe70d2082a572dc480fe9a66e501:api/v1/valkey_types.go",
    17: GH + "ghillie/runtime.py",
    18: GH + "pyproject.toml",
    19: GH + "Dockerfile",
    "design": KH + "docs/khufu-design.md",
    "terms": KH + "docs/terms-of-reference.md",
}
# Numbered sources use the original design footnotes. Each row specifies its
# own evidence class, paragraph, references, downstream tasks and assertions.
CASES = {
    "KH-HZ-VALKEY-GVK": (
        "HZ-P1",
        OBSERVED,
        (8, 10, 15, 16),
        "3.2.2 3.3.4 4.3.2",
        "qualified-gvk primary-shards replica-behaviour",
    ),
    "KH-HZ-GHILLIE-HEALTH": (
        "HZ-P2",
        REQUIRED,
        (17, "terms", "design"),
        "4.2.3 4.3.2 4.3.3",
        "seed-event create-report verify-deterministic-content",
    ),
    "KH-HZ-GHILLIE-ENV": (
        "HZ-P2",
        OBSERVED,
        (11, 12, 17),
        "4.2.1 4.2.3 4.3.2",
        "secrets.existingSecretName envFrom GHILLIE_DATABASE_URL",
    ),
    "KH-HZ-GHILLIE-DRIVER": (
        "HZ-P2",
        OBSERVED,
        (18, 19, 17),
        "4.2.2 4.2.3 4.3.2",
        "installed-image asyncpg database-operation",
    ),
    "KH-HZ-KUBE-RANGE": (
        "HZ-P3",
        OBSERVED,
        (2, "design"),
        "3.1.1 4.1.3 4.3.3",
        "locked-node chart-intersection reject-empty",
    ),
    "KH-HZ-URI-SCHEME": (
        "HZ-P4",
        OBSERVED,
        (5, 8, 10, 11, 17),
        "3.2.3 3.3.3 4.2.1 4.2.3",
        "corbusier-redis ghillie-client-scheme percent-encoding",
    ),
    "KH-HZ-IMAGE-NAME": (
        "HZ-P4",
        OBSERVED,
        (2, "design"),
        "2.3.2 4.1.1 4.1.2 4.3.3",
        "qualified-tag podman-image node-image pod-image",
    ),
    "KH-HZ-INGRESS-HOST": (
        "HZ-P5",
        OBSERVED,
        (9, "design"),
        "4.3.1 4.3.2 4.3.3",
        "empty-host distinct-hosts explicit-class reject-ambiguity",
    ),
}


# Source facts describe the historical inputs. They are never acceptance results.
FACTS = {
    "KH-HZ-VALKEY-GVK": {
        "helpers": "valkey.io/v1alpha1",
        "upstream": "hyperspike.io/v1",
        "kind": "Valkey",
        "nodes": "primary shards",
        "replicas": "creates extra primary nodes",
        "replicas_one": "does not establish high availability",
    },
    "KH-HZ-GHILLIE-HEALTH": {
        "without_database": "health only",
        "domain": "report",
    },
    "KH-HZ-GHILLIE-ENV": {
        "helper": "DATABASE_URL",
        "chart": "envFrom",
        "runtime": "GHILLIE_DATABASE_URL",
    },
    "KH-HZ-GHILLIE-DRIVER": {
        "driver": "asyncpg",
        "group": "development",
        "image": "wheel only",
    },
    "KH-HZ-KUBE-RANGE": {"chart": "Wildside", "kubernetes": ">=1.26.0-0 <1.32.0-0"},
    "KH-HZ-URI-SCHEME": {
        "corbusier": "redis encoded",
        "ghillie": "valkey interpolated",
    },
    "KH-HZ-IMAGE-NAME": {"builder": "Podman short name", "resolver": "Kubernetes"},
    "KH-HZ-INGRESS-HOST": {"application": "ghillie", "host": ""},
}


TITLES = {
    "KH-HZ-VALKEY-GVK": "Valkey resource identity and topology",
    "KH-HZ-GHILLIE-HEALTH": "Health without report functionality",
    "KH-HZ-GHILLIE-ENV": "Ghillie database binding",
    "KH-HZ-GHILLIE-DRIVER": "Ghillie runtime driver availability",
    "KH-HZ-KUBE-RANGE": "Wildside chart and node compatibility",
    "KH-HZ-URI-SCHEME": "Cache client scheme and credential encoding",
    "KH-HZ-IMAGE-NAME": "Container image name resolution",
    "KH-HZ-INGRESS-HOST": "Catch-all ingress routing",
}


def _register() -> list[dict[str, typ.Any]]:
    """Read pending evidence separately from its independent expectations.

    Returns
    -------
    list[dict[str, Any]]
        The eight case records in the fixture.
    """
    register = tomllib.loads(REGISTER.read_text(encoding="utf-8"))
    assert set(register) == {"design_blob", "cases"}, "Unknown register fields"
    assert register["design_blob"] == "d88b5e9b1694709dc2168628e8289190a3fa3c6e", (
        "Wrong design"
    )
    return register["cases"]


def test_hazard_coverage() -> None:
    """Detect missing, extra or duplicate cases and new design paragraphs."""
    section = DESIGN.split("### 3.2. Hazards the contract must expose")[1].split(
        "## 4."
    )[0]
    paragraphs = section.strip().split("\n\n")
    normalized = (" ".join(p.split()).encode() for p in paragraphs)
    actual = [hashlib.sha256(text).hexdigest() for text in normalized]
    assert actual == list(PARAGRAPHS.values()), "Reconcile changed hazard paragraphs"
    cases = _register()
    ids = sorted(row["case_id"] for row in cases)
    assert ids == sorted(CASES), "Wrong case inventory"
    covered = {row["paragraph_id"] for row in cases}
    assert covered == PARAGRAPHS.keys(), "Missing paragraph"


@pytest.mark.parametrize("case_id", CASES)
def test_pending_hazard(case_id: str) -> None:
    """Keep distinct source and acceptance requirements attached to their owners."""
    (row,) = [item for item in _register() if item["case_id"] == case_id]
    paragraph, evidence, sources, owners, assertions = CASES[case_id]
    fields = (
        "case_id paragraph_id evidence_class status sources "
        "closure_tasks expected hazard observed"
    )
    assert set(row) == set(fields.split()), "Unexpected case fields"
    assert row["paragraph_id"] == paragraph, "Wrong hazard paragraph"
    assert row["evidence_class"] == evidence, "Evidence reclassified"
    assert row["status"] == "pending", "Require a reviewed closure witness"
    assert row["sources"] == [SOURCES[key] for key in sources], "Source drift"
    assert row["closure_tasks"] == owners.split(), "Wrong closure tasks"
    _check_observation(case_id, row["observed"])
    assert row["expected"] == assertions.split(), "Weakened acceptance"
    if row["hazard"] != TITLES[case_id]:
        pytest.fail("Unknown hazard title")
    for task in owners.split():
        assert f"] {task}." in ROADMAP, "Unknown closure task"


def _check_observation(case_id: str, observed: dict[str, str]) -> None:
    """Compare every role without including rejected data in test diagnostics."""
    if observed != FACTS[case_id]:
        pytest.fail("Source observation drift")


REVERSALS = [
    (case_id, left, right)
    for case_id, roles in FACTS.items()
    for left, right in combinations(roles, 2)
    if roles[left] != roles[right]
]


@hp.given(swap=st.sampled_from(REVERSALS))
@hp.example(swap=("KH-HZ-VALKEY-GVK", "helpers", "upstream"))
@hp.example(swap=("KH-HZ-VALKEY-GVK", "nodes", "replicas"))
@hp.example(swap=("KH-HZ-GHILLIE-ENV", "helper", "runtime"))
@hp.example(swap=("KH-HZ-URI-SCHEME", "corbusier", "ghillie"))
def test_reversed_observation(swap: tuple[str, str, str]) -> None:
    """Swapping distinct observations must fail even with all roles present."""
    _require_rejection(*swap)


@pytest.mark.parametrize(("case_id", "left", "right"), REVERSALS)
def test_every_reversal(case_id: str, left: str, right: str) -> None:
    """Exercise every unequal pair independently of Hypothesis settings."""
    _require_rejection(case_id, left, right)


def _require_rejection(case_id: str, left: str, right: str) -> None:
    """Swap two recorded roles and require the specific drift diagnostic."""
    (row,) = [item for item in _register() if item["case_id"] == case_id]
    facts = row["observed"].copy()
    facts[left], facts[right] = facts[right], facts[left]
    with pytest.raises(pytest.fail.Exception, match="Source observation drift"):
        _check_observation(case_id, facts)
