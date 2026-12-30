"""Plan explicit Traefik routes without trusting catch-all chart defaults."""

import dataclasses as dc
import re

_LABEL = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?")


def hosts(scope: str, applications: tuple[str, ...]) -> tuple[str, ...]:
    """Bind each application to the complete frozen worktree digest.

    Returns
    -------
    tuple[str, ...]
        For example, ghillie and episodic receive distinct names under .test.

    Raises
    ------
    ValueError
        A repeated application could mask an ambiguous route.
    """
    valid = (
        re.fullmatch(r"[0-9a-f]{64}", scope),
        applications,
        len(set(applications)) == len(applications),
        all(_LABEL.fullmatch(app) for app in applications),
    )
    if not all(valid):
        msg = "Invalid ingress route selection"
        raise ValueError(msg)
    return tuple(f"{app}.{scope[:32]}.{scope[32:]}.test" for app in applications)


@dc.dataclass(frozen=True, slots=True)
class Ingress:
    """Bind a route inventory to one chart and controller image."""

    chart: str
    image: str
    hosts: tuple[str, ...]

    def verify(
        self, chart: str, image: str, routes: tuple[tuple[str, str], ...]
    ) -> None:
        """Check all owned rules before probing, regardless of render order.

        Raises
        ------
        ValueError
            For example, a second copy of a valid rule is ambiguous.
        """
        if (chart, image) != (self.chart, self.image):
            msg = "Traefik pin mismatch"
            raise ValueError(msg)
        expected = [("traefik", host) for host in self.hosts]
        if sorted(routes) != sorted(expected):
            msg = "Unexpected ingress routes"
            raise ValueError(msg)
