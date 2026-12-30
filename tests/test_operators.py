"""Exercise both sides of the operator port with an unqualified test lock."""

import dataclasses as dc
import tomllib
from pathlib import Path

import pytest
from pytest_bdd import given, scenario, then, when

from khufu.application.operators import reconcile_operators
from khufu.domain.operators import Controller, Observation, Operator
from khufu.platform.lock import PlatformLock

SOURCE = (Path(__file__).parent / "fixtures/platform/unqualified.toml").read_bytes()
LOCK = PlatformLock(SOURCE)
READY = Controller(generation=3, observed=3, available=1)


@dc.dataclass(slots=True)
class Cluster:
    """Record all observations and emulate immediate installation."""

    state: dict[str, Observation] = dc.field(default_factory=dict)
    events: list[str] = dc.field(default_factory=list)

    def observe(self, operator: Operator) -> Observation | None:
        """Read a complete installation or authoritative absence.

        Returns
        -------
        Observation | None
            The current state for this chart.
        """
        self.events.append(f"read {operator.name}")
        return self.state.get(operator.name)

    def install(self, operator: Operator) -> None:
        """Expose installation effects to the next read."""
        self.events.append(f"install {operator.name}")
        self.state[operator.name] = Observation(
            operator, established=True, controllers=(READY,), webhook_endpoints=(1,)
        )


def test_cold_and_existing() -> None:
    """Require the pair preflight and independent chart, image and schema pins."""
    cluster = Cluster()
    reconcile_operators(LOCK, cluster)
    reads = ["read cnpg", "read valkey"]
    assert cluster.events == [*reads, "install cnpg", "install valkey", *reads], (
        "cold install must observe both siblings before and after writes"
    )
    inventory = tomllib.loads(SOURCE.decode())
    for name, gvk in (
        ("cnpg", "postgresql.cnpg.io/v1/Cluster"),
        ("valkey", "hyperspike.io/v1/Valkey"),
    ):
        pin = cluster.state[name].pin
        image = inventory["images"][f"{name}_controller"]
        assert pin.image == f"{image['image']}@sha256:{image['sha256']}", (
            "wrong controller image"
        )
        assert pin.chart == inventory["charts"][name]["sha256"], "wrong chart digest"
        chart = inventory["charts"][name]
        assert pin.chart_source.repository == chart["repository"], "wrong chart source"
        assert pin.chart_source.revision == chart["revision"], "wrong chart revision"
        assert pin.chart_version == chart["version"], "wrong chart version"
        schema = inventory["schemas"][gvk]
        assert pin.schema_source.repository == schema["repository"], (
            "wrong schema source"
        )
        assert pin.schema_source.revision == schema["revision"], "wrong schema revision"
        assert pin.schema == inventory["schemas"][gvk]["sha256"], "wrong schema digest"
        assert pin.gvk == gvk, "wrong resource kind"
    cluster.events.clear()
    reconcile_operators(LOCK, cluster)
    assert cluster.events == reads, "healthy retry must only observe"


@pytest.mark.parametrize(
    ("controllers", "endpoints", "established"),
    [
        ((), (1,), True),
        ((READY, Controller(3, 2, 1)), (1,), True),
        ((Controller(3, 3, 0),), (1,), True),
        ((READY,), (), True),
        ((READY,), (1, 0), True),
        ((READY,), (1,), False),
    ],
)
def test_incomplete(
    controllers: tuple[Controller, ...],
    endpoints: tuple[int, ...],
    *,
    established: bool,
) -> None:
    """Each readiness predicate must block a write for the absent sibling."""
    cluster = Cluster()
    reconcile_operators(LOCK, cluster)
    pin = cluster.state["cnpg"].pin
    cluster.state = {
        "cnpg": Observation(
            pin,
            established=established,
            controllers=controllers,
            webhook_endpoints=endpoints,
        )
    }
    cluster.events.clear()
    with pytest.raises(ValueError, match="OPERATOR_NOT_READY"):
        reconcile_operators(LOCK, cluster)
    assert cluster.events == ["read cnpg", "read valkey"], (
        "partial readiness must stop both writes"
    )


def test_interrupted_install() -> None:
    """An interrupted write survives and retry observes it before resuming."""

    class Interrupted(Cluster):
        """Lose the first reply immediately after installation."""

        def install(self, operator: Operator) -> None:
            """Interrupt after the first successful effect.

            Raises
            ------
            InterruptedError
                When the first controller is installed.
            """
            super().install(operator)
            if operator.name == "cnpg":
                raise InterruptedError

    cluster = Interrupted()
    with pytest.raises(InterruptedError):
        reconcile_operators(LOCK, cluster)
    cluster.events.clear()
    reconcile_operators(LOCK, cluster)
    assert cluster.events == [
        "read cnpg",
        "read valkey",
        "install valkey",
        "read cnpg",
        "read valkey",
    ], "retry must skip the surviving installation"


@scenario("features/operators.feature", "Existing schema drift blocks a cold sibling")
def test_schema_drift() -> None:
    """Never use an ordinary installation to upgrade existing CRDs."""


@given("CNPG is absent and Valkey has a different schema", target_fixture="drift")
def divergent() -> Cluster:
    """Seed a conflict only in the second operator.

    Returns
    -------
    Cluster
        A partially populated environment.
    """
    cluster = Cluster()
    reconcile_operators(LOCK, cluster)
    live = cluster.state["valkey"]
    cluster.state = {"valkey": dc.replace(live, pin=dc.replace(live.pin, schema="old"))}
    cluster.events.clear()
    return cluster


@when("the worker reconciles both operators")
def refuse(drift: Cluster) -> None:
    """Expect a refusal specific to identity drift."""
    with pytest.raises(ValueError, match="OPERATOR_DRIFT"):
        reconcile_operators(LOCK, drift)


@then("neither operator is installed")
def unchanged(drift: Cluster) -> None:
    """Require both reads and no effects."""
    assert drift.events == ["read cnpg", "read valkey"], (
        "schema drift must stop both writes"
    )


def test_silent_install_failure() -> None:
    """A successful installer return cannot substitute for observed resources."""

    class Empty(Cluster):
        """Simulate a chart that rendered no matching resources."""

        def install(self, operator: Operator) -> None:
            """Record the attempt without producing a resource."""
            self.events.append(f"attempt {operator.name}")

    cluster = Empty()
    with pytest.raises(ValueError, match="OPERATOR_NOT_READY"):
        reconcile_operators(LOCK, cluster)
    assert cluster.events[-4:] == [
        "attempt cnpg",
        "attempt valkey",
        "read cnpg",
        "read valkey",
    ], "installer success still requires fresh observations"
