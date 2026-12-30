"""Verify retirement evidence from the Episodic and Corbusier acceptance suite."""

import dataclasses as dc
import re
from collections import Counter
from itertools import product

from tests.coexistence import Candidate, Deployment, require_evidence

_SERVICES = {"episodic": 1, "corbusier": 2}


@dc.dataclass(frozen=True, slots=True)
class Observation:
    """Bind an operation to its build, authenticated target and resource UIDs.

    Data holds PostgreSQL and, for Corbusier, Valkey result digests in that
    order. The collector supplies sorted owned UIDs and an event sequence
    from the same locked scenario. No database values or connection strings.
    """

    build: Deployment
    target: Candidate
    cnpg: str
    valkey: str
    resources: tuple[str, ...]
    data: tuple[str, ...]
    receipt: str
    sequence: int


@dc.dataclass(frozen=True, slots=True)
class Retirement:
    """Record both writes, confirmed removal and a fresh surviving read."""

    removed: Observation
    retained: Observation
    deleted: Observation
    read: Observation


def _write(event: Observation) -> None:
    """Require service evidence, for example both result digests for Corbusier."""
    require_evidence(event.target.marker.strip())
    require_evidence(event.cnpg.strip() and event.valkey.strip())
    require_evidence(event.cnpg != event.valkey)
    require_evidence(event.resources and all(uid.strip() for uid in event.resources))
    require_evidence(tuple(sorted(set(event.resources))) == event.resources)
    require_evidence({event.cnpg, event.valkey}.isdisjoint(event.resources))
    require_evidence(len(event.data) == _SERVICES[event.build.app])
    require_evidence(all(re.fullmatch(r"[0-9a-f]{64}", d) for d in event.data))
    require_evidence(event.sequence > 0)


def _operators(first: Observation, second: Observation) -> None:
    """Require stable operator identities, for example one CNPG UID per target."""
    left = first.cnpg, first.valkey
    right = second.cnpg, second.valkey
    if first.target == second.target:
        require_evidence(left == right)
        require_evidence(set(first.resources).isdisjoint(second.resources))
    else:
        require_evidence(set(left).isdisjoint(right))


def _transition(case: Retirement, builds: tuple[Deployment, Deployment]) -> None:
    """Check survival, for example detect a replacement database operator."""
    first, second = case.removed, case.retained
    require_evidence({first.build, second.build} == set(builds))
    _write(first)
    _write(second)
    _operators(first, second)
    require_evidence(max(first.sequence, second.sequence) < case.deleted.sequence)
    require_evidence(case.deleted.sequence < case.read.sequence)
    require_evidence(
        case.deleted
        == dc.replace(
            first,
            resources=(),
            data=(),
            receipt=case.deleted.receipt,
            sequence=case.deleted.sequence,
        )
    )
    require_evidence(
        case.read
        == dc.replace(
            second,
            receipt=case.read.receipt,
            sequence=case.read.sequence,
        )
    )


def verify_retirements(
    builds: tuple[Deployment, Deployment], cases: tuple[Retirement, ...]
) -> None:
    """Require one complete run per layout and retirement order.

    For example, a shared-only suite cannot qualify separate environments.

    Failed checks propagate ValueError from the shared evidence assertion.
    """
    require_evidence({build.app for build in builds} == set(_SERVICES))
    require_evidence(builds[0].digest != builds[1].digest)
    for build in builds:
        require_evidence(
            re.fullmatch(r"[a-f0-9]{64}", build.scope) and build.image.strip()
        )
        require_evidence(re.fullmatch(r"[a-f0-9]{40}", build.revision))
        require_evidence(re.fullmatch(r"sha256:[a-f0-9]{64}", build.digest))
    coverage = Counter(
        (case.removed.build.app, case.removed.target == case.retained.target)
        for case in cases
    )
    require_evidence(coverage == Counter(product(_SERVICES, (False, True))))
    receipts: set[str] = set()
    platform = cases[0].removed.target.platform
    require_evidence(re.fullmatch(r"[a-f0-9]{64}", platform))
    for case in cases:
        _transition(case, builds)
        for event in (case.removed, case.retained, case.deleted, case.read):
            require_evidence(event.target.platform == platform)
            require_evidence(event.receipt.strip() and event.receipt not in receipts)
            receipts.add(event.receipt)
