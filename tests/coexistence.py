"""Compare independently collected public receipts for the live estate suite."""

import dataclasses as dc
import re
from collections import Counter
from itertools import product

from khufu.domain.ingress import hosts

CONSUMERS = ("corbusier", "episodic", "ghillie", "wildside")
_WORKTREE_COUNT = 2


@dc.dataclass(frozen=True, slots=True)
class Candidate:
    """Identify a single authenticated cluster and its platform lock."""

    marker: str
    platform: str


@dc.dataclass(frozen=True, slots=True)
class Deployment:
    """Identify the checkout, source and loaded image for one application."""

    scope: str
    app: str
    revision: str
    image: str
    digest: str


@dc.dataclass(frozen=True, slots=True)
class Observed:
    """Project resource identity without recording any Secret contents."""

    target: Candidate
    deployment: Deployment
    namespace: str
    release: str
    secret_uids: tuple[str, ...]
    routes: tuple[tuple[str, str], ...]


def require_evidence(condition: object) -> None:
    """Enforce a receipt invariant.

    Raises
    ------
    ValueError
        For example, an unobserved application blocks qualification.
    """
    if not condition:
        msg = "Invalid estate inventory or coverage"
        raise ValueError(msg)


def _unique(values: list[str]) -> None:
    """Reject missing or shared identities, for example reused Secret UIDs."""
    require_evidence(all(value.strip() for value in values))
    require_evidence(len(values) == len(set(values)))


def _selection(expected: tuple[Deployment, ...]) -> None:
    """Require both worktrees, for example even after a partial rollout."""
    scopes = {item.scope for item in expected}
    require_evidence(len(scopes) == _WORKTREE_COUNT)
    require_evidence(
        Counter((item.scope, item.app) for item in expected)
        == Counter(product(scopes, CONSUMERS))
    )
    for item in expected:
        require_evidence(re.fullmatch(r"[a-f0-9]{40}", item.revision))
        require_evidence(re.fullmatch(r"sha256:[a-f0-9]{64}", item.digest))
        require_evidence(re.fullmatch(r"[^\s@]+/[^\s@:]+:[\w.-]+", item.image))
    _unique([item.image for item in expected])


def verify(
    target: Candidate, expected: tuple[Deployment, ...], rows: tuple[Observed, ...]
) -> None:
    """Compare the planned build set and authenticated resource observations.

    For example, reversed arrival order is harmless but a repeated UID fails.
    The collector owns observation authenticity and application operations.
    """
    _selection(expected)
    require_evidence(target.marker.strip())
    require_evidence(re.fullmatch(r"[a-f0-9]{64}", target.platform))
    require_evidence(Counter(row.deployment for row in rows) == Counter(expected))
    for row in rows:
        require_evidence(row.target == target)
        require_evidence(row.secret_uids)
        deployment = row.deployment
        (host,) = hosts(deployment.scope, (deployment.app,))
        require_evidence(row.routes == (("traefik", host),))
    _unique([row.namespace for row in rows])
    _unique([row.release for row in rows])
    _unique([uid for row in rows for uid in row.secret_uids])
