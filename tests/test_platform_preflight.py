"""Verify the exact six-chart preflight against controlled source bytes."""

import dataclasses as dc
import hashlib
import json
import tomllib

import hypothesis as hyp
import pytest
from hypothesis import strategies as st
from pytest_bdd import given, scenario, then, when

from khufu.platform.compatibility import Chart, Helm, accepts, preflight
from khufu.platform.lock import PlatformLock
from tests.test_platform_lock import SOURCE

WILDSIDE = ">=1.26.0-0 <1.32.0-0"
HELM = Helm("1.2.3", b"test-executable")
FIELDS = tomllib.loads(SOURCE.decode())


def _case(source: bytes = SOURCE) -> tuple[PlatformLock, tuple[Chart, ...]]:
    """Construct an internally consistent test inventory.

    Returns
    -------
    tuple[PlatformLock, tuple[Chart, ...]]
        Six independent observations and their pinned inventory.
    """
    raw = source.replace(b'kube_version = ""', f'kube_version = "{WILDSIDE}"'.encode())
    raw = raw.replace(
        FIELDS["tools"]["helm"]["sha256"].encode(),
        hashlib.sha256(HELM.executable).hexdigest().encode(),
    )
    charts = []
    for name, row in FIELDS["charts"].items():
        constraint = WILDSIDE if name == "wildside" else row["kube_version"]
        data = json.dumps({"name": name, "kubeVersion": constraint}).encode()
        raw = raw.replace(
            row["sha256"].encode(), hashlib.sha256(data).hexdigest().encode()
        )
        charts.append(Chart(name, row["revision"], row["version"], constraint, data))
    return PlatformLock(raw), tuple(charts)


LOCK, CHARTS = _case()


@hyp.given(st.integers(min_value=0, max_value=100))
@hyp.example(26)
@hyp.example(32)
def test_stable_bounds(minor: int) -> None:
    """A stable node includes the lower bound but excludes the upper one."""
    version = f"1.{minor}.0"
    assert accepts(version, WILDSIDE) == (26 <= minor < 32), "wrong interval"
    assert accepts(version, ""), "missing constraint should accept a stable version"


@pytest.mark.parametrize(
    "value", [">=1.26.0-1", ">=1.26.0 garbage", "<1.32", "1.2.*", " "]
)
def test_bad_range(value: str) -> None:
    """Do not approximate unsupported Helm syntax."""
    with pytest.raises(ValueError, match="UNSUPPORTED_CHART_CONSTRAINT"):
        accepts("1.31.0", value)


@pytest.mark.parametrize("node", ["1.26.0-rc.1", "1.26.00", "1.26.0+build"])
def test_bad_node(node: str) -> None:
    """No prerelease node is treated as stable."""
    with pytest.raises(ValueError, match="INVALID_NODE_VERSION"):
        accepts(node, "")


def test_all_six() -> None:
    """The node and every independent observation must agree."""
    raw = FIELDS["images"]["node"]
    marker = f'image = "{raw["image"]}"\nversion = "1.2.3"'.encode()
    source = SOURCE.replace(marker, marker.replace(b"1.2.3", b"1.31.0"))
    accepted, charts = _case(source)
    preflight(accepted, tuple(reversed(charts)), HELM)


@pytest.mark.parametrize(
    "helm", [Helm("1.2.4", HELM.executable), Helm(HELM.version, b"other")]
)
def test_tool(helm: Helm) -> None:
    """A matching version cannot substitute for matching executable bytes."""
    with pytest.raises(ValueError, match="HELM_PIN_MISMATCH"):
        preflight(LOCK, CHARTS, helm)


@pytest.mark.parametrize("index", range(6))
def test_each_chart(index: int) -> None:
    """Reject omitted, repeated, replaced and altered chart inputs."""
    chart = CHARTS[index]
    remaining = CHARTS[:index] + CHARTS[index + 1 :]
    for rows in (remaining, (*CHARTS, chart), (*remaining, remaining[0])):
        with pytest.raises(ValueError, match="CHART_INVENTORY"):
            preflight(LOCK, rows, HELM)
    for altered in (
        dc.replace(chart, source=b"tampered"),
        dc.replace(chart, revision="other"),
        dc.replace(chart, constraint=""),
        dc.replace(chart, version="other"),
    ):
        with pytest.raises(ValueError, match="CHART_PIN_MISMATCH"):
            preflight(LOCK, (*remaining, altered), HELM)


@scenario("features/platform_preflight.feature", "Wildside excludes the node")
def test_disjoint() -> None:
    """The rejection must identify the exact incompatible input."""


@given("six chart observations including Wildside")
def complete() -> None:
    """Assert a complete witness before testing a refusal."""
    assert len(CHARTS) == 6, "incomplete witness"


@when("the locked node is outside the Wildside range", target_fixture="diagnostic")
def check_range() -> str:
    """Observe the range diagnostic.

    Returns
    -------
    str
        Exact failed row and constraint.
    """
    with pytest.raises(ValueError, match="EMPTY_PLATFORM_INTERSECTION") as error:
        preflight(LOCK, CHARTS, HELM)
    return str(error.value)


@then("the rejection identifies Wildside and its range")
def identified(diagnostic: str) -> None:
    """Require the reported constraint to match the actual chart."""
    assert f"wildside {WILDSIDE}" in diagnostic, "wrong conflicting chart"
