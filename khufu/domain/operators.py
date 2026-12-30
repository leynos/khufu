"""Decide whether a pinned operator is absent, ready or unsafe to change."""

import dataclasses as dc


@dc.dataclass(frozen=True, slots=True)
class Source:
    """Identify an immutable upstream revision for packaged bytes."""

    repository: str
    revision: str


@dc.dataclass(frozen=True, slots=True)
class Operator:
    """Identify a chart, controller image and required CRD by immutable pins."""

    name: str
    chart: str
    image: str
    gvk: str
    schema: str
    chart_source: Source
    chart_version: str
    schema_source: Source


@dc.dataclass(frozen=True, slots=True)
class Controller:
    """Capture generation and available replica count for one deployment."""

    generation: int
    observed: int
    available: int

    def current(self) -> bool:
        """Reject stale observations, for example generation two after three.

        Returns
        -------
        bool
            Whether this generation has available replicas.
        """
        return (
            self.generation > 0
            and self.observed == self.generation
            and self.available > 0
        )


@dc.dataclass(frozen=True, slots=True)
class Observation:
    """Summarize every required controller and webhook for an owned release."""

    pin: Operator
    established: bool
    controllers: tuple[Controller, ...]
    webhook_endpoints: tuple[int, ...]

    def require_ready(self, expected: Operator) -> None:
        """Reject drift or incomplete readiness, including empty selectors.

        For example, a single unreachable webhook blocks the whole installation.

        Raises
        ------
        ValueError
            When existing resources cannot authorize custom resources.
        """
        if self.pin != expected:
            msg = "OPERATOR_DRIFT"
            raise ValueError(msg)
        if not (self.established and self.controllers and self.webhook_endpoints):
            msg = "OPERATOR_NOT_READY"
            raise ValueError(msg)
        if min(self.webhook_endpoints) < 1 or not all(
            Controller.current(controller) for controller in self.controllers
        ):
            msg = "OPERATOR_NOT_READY"
            raise ValueError(msg)
