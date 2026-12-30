"""Challenge the inventory comparison independently of real cluster receipts."""

import dataclasses as dc
from itertools import product

import pytest

from tests.coexistence import Candidate, Deployment, Observed, verify

_APPS = ("episodic", "ghillie", "wildside", "corbusier")
_SCOPES = ("a" * 64, "b" * 64)
_TARGET = Candidate("environment-uid", "c" * 64)
_EXPECTED = tuple(
    Deployment(
        scope=scope,
        app=app,
        revision=f"{index:040x}",
        image=f"localhost/{app}:build-{index}",
        digest=f"sha256:{index:064x}",
    )
    for index, (scope, app) in enumerate(product(_SCOPES, _APPS), start=1)
)
_ROWS = tuple(
    Observed(
        target=_TARGET,
        deployment=item,
        namespace=f"ns-{index}",
        release=f"kh-{item.app}-{item.scope[0]}",
        secret_uids=(f"uid-{index}",),
        routes=(("traefik", f"{item.app}.{item.scope[:32]}.{item.scope[32:]}.test"),),
    )
    for index, item in enumerate(_EXPECTED)
)


def test_coexistence() -> None:
    """The inventory need not arrive in planning order."""
    verify(_TARGET, _EXPECTED, _ROWS[::-1])


@pytest.mark.parametrize(
    "replacement",
    [
        _ROWS[4],
        dc.replace(_ROWS[0], namespace=_ROWS[4].namespace),
        dc.replace(_ROWS[0], release=_ROWS[4].release),
        dc.replace(_ROWS[0], secret_uids=("isolated", *_ROWS[4].secret_uids)),
        dc.replace(_ROWS[0], secret_uids=()),
        dc.replace(_ROWS[0], routes=_ROWS[4].routes),
        dc.replace(_ROWS[0], routes=(("", ""),)),
        dc.replace(_ROWS[0], target=dc.replace(_TARGET, marker="foreign")),
        dc.replace(_ROWS[0], target=dc.replace(_TARGET, platform="d" * 64)),
        dc.replace(_ROWS[0], deployment=dc.replace(_EXPECTED[0], revision="e" * 40)),
        dc.replace(
            _ROWS[0], deployment=dc.replace(_EXPECTED[0], digest=_EXPECTED[4].digest)
        ),
    ],
)
def test_collision(replacement: Observed) -> None:
    """Detect stale observations or conflicting ownership across worktrees."""
    with pytest.raises(ValueError, match="inventory"):
        verify(_TARGET, _EXPECTED, (replacement, *_ROWS[1:]))


def test_aliased_tag() -> None:
    """Even matching observed and planned tags cannot alias another build."""
    changed = dc.replace(_EXPECTED[0], image=_EXPECTED[4].image)
    observation = dc.replace(_ROWS[0], deployment=changed)
    with pytest.raises(ValueError, match="inventory"):
        verify(_TARGET, (changed, *_EXPECTED[1:]), (observation, *_ROWS[1:]))


@pytest.mark.parametrize("size", [0, 4, 7])
def test_incomplete(size: int) -> None:
    """A matching subset is still incomplete."""
    with pytest.raises(ValueError, match="inventory"):
        verify(_TARGET, _EXPECTED[:size], _ROWS[:size])
