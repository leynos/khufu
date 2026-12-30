"""Exercise the combined stack verifier with deliberately broken observations."""

import dataclasses as dc

import pytest

from tests.coexistence import Candidate, Deployment
from tests.combined_stack import Observation, Retirement, verify_retirements

_EP = Deployment("1" * 64, "episodic", "a" * 40, "ep", "sha256:" + "a" * 64)
_CB = Deployment("2" * 64, "corbusier", "b" * 40, "cb", "sha256:" + "b" * 64)
_BUILDS = (_EP, _CB)


def _case(*, shared: bool, removed: Deployment) -> Retirement:
    """Construct independent writes and a later read, for example after deleting EP.

    Returns
    -------
    Retirement
        Complete receipts for a single layout and order.
    """
    survivor = _CB if removed == _EP else _EP
    prefix = f"{shared}-{removed.app}"
    first = Candidate(prefix, "d" * 64)
    second = first if shared else dc.replace(first, marker=prefix + "-other")

    def write(build: Deployment, target: Candidate) -> Observation:
        """Attach per-target operator identities and application data.

        Returns
        -------
        Observation
            A single write with service-specific digests.
        """
        key = target.marker
        data = ("1" * 64,) if build == _EP else ("2" * 64, "3" * 64)
        return Observation(
            build,
            target,
            key + "-cnpg",
            key + "-valkey",
            (build.app,),
            data,
            prefix + build.app,
            1,
        )

    prior = write(removed, first)
    retained = write(survivor, second)
    return Retirement(
        prior,
        retained,
        dc.replace(
            prior, resources=(), data=(), receipt=prefix + "-deleted", sequence=2
        ),
        dc.replace(retained, receipt=prefix + "-read", sequence=3),
    )


_CASES = (
    _case(shared=False, removed=_EP),
    _case(shared=False, removed=_CB),
    _case(shared=True, removed=_EP),
    _case(shared=True, removed=_CB),
)


def test_retirements() -> None:
    """Collection order is immaterial when all four observations are present."""
    verify_retirements(_BUILDS, tuple(reversed(_CASES)))


@pytest.mark.parametrize("cases", [_CASES[:-1], (*_CASES, _CASES[0])])
def test_incomplete_coverage(cases: tuple[Retirement, ...]) -> None:
    """A missing layout or repeated case blocks qualification."""
    with pytest.raises(ValueError, match="inventory"):
        verify_retirements(_BUILDS, cases)


_CASE = _CASES[0]
_READ = _CASE.read
_DELETE = _CASE.deleted


@pytest.mark.parametrize(
    "defect",
    [
        dc.replace(_CASE, read=dc.replace(_READ, data=("4" * 64, "3" * 64))),
        dc.replace(_CASE, read=dc.replace(_READ, data=("2" * 64, "5" * 64))),
        dc.replace(_CASE, read=dc.replace(_READ, cnpg="replacement")),
        dc.replace(_CASE, read=dc.replace(_READ, resources=())),
        dc.replace(_CASE, read=dc.replace(_READ, target=_DELETE.target)),
        dc.replace(_CASE, deleted=dc.replace(_DELETE, valkey="replacement")),
        dc.replace(_CASE, deleted=dc.replace(_DELETE, resources=("pvc",))),
        dc.replace(_CASE, read=dc.replace(_READ, sequence=_DELETE.sequence)),
        dc.replace(_CASE, read=dc.replace(_READ, receipt=_CASE.retained.receipt)),
        dc.replace(_CASE, read=dc.replace(_READ, build=dc.replace(_CB, image="other"))),
        dc.replace(_CASE, read=dc.replace(_READ, receipt=_CASES[1].read.receipt)),
    ],
)
def test_retirement_defects(defect: Retirement) -> None:
    """A single corrupted event must invalidate an otherwise complete run."""
    with pytest.raises(ValueError, match="inventory"):
        verify_retirements(_BUILDS, (defect, *_CASES[1:]))


def test_health_only() -> None:
    """Consistently missing Valkey evidence is insufficient even for a healthy app."""
    defect = dc.replace(
        _CASE,
        retained=dc.replace(_CASE.retained, data=("2" * 64,)),
        read=dc.replace(_READ, data=("2" * 64,)),
    )
    with pytest.raises(ValueError, match="inventory"):
        verify_retirements(_BUILDS, (defect, *_CASES[1:]))


def test_shared_operator() -> None:
    """Different operator UIDs in a shared environment invalidate both snapshots."""
    shared = _CASES[2]
    defect = dc.replace(
        shared,
        retained=dc.replace(shared.retained, cnpg="other"),
        read=dc.replace(shared.read, cnpg="other"),
    )
    with pytest.raises(ValueError, match="inventory"):
        verify_retirements(_BUILDS, (*_CASES[:2], defect, _CASES[3]))
