"""Cross-check selection and receipt coverage with independent pair projections."""

import dataclasses as dc
from itertools import combinations

import pytest

from tests import estate_matrix as matrix

_CANDIDATE = "1" * 64
_COUNT = 64
_LIVE = matrix.select()


def _receipts(cells: tuple[matrix.Cell, ...], mode: str) -> tuple[matrix.Receipt, ...]:
    """Supply constructed observations.

    Returns
    -------
    tuple[matrix.Receipt, ...]
        One distinct receipt per case, for example live smoke.
    """
    return tuple(
        matrix.Receipt(cell, mode, _CANDIDATE, f"{mode}-{index}", "passed")
        for index, cell in enumerate(cells)
    )


_OFFLINE = _receipts(matrix.PRODUCT, "offline")
_RUNS = _receipts(_LIVE, "live")
_ALL_LIVE = _receipts(matrix.PRODUCT, "live")


def test_product() -> None:
    """Every axis pair must occur in the smaller live selection."""
    assert len(set(matrix.PRODUCT)) == _COUNT, "Wrong requested dimensions"
    assert 0 < len(_LIVE) < _COUNT, "Live subset missing"
    assert matrix.select() == _LIVE, "Selection changed"
    for first, second in combinations(range(len(matrix.Cell._fields)), 2):
        expected = {(c[first], c[second]) for c in matrix.PRODUCT}
        actual = {(c[first], c[second]) for c in _LIVE}
        assert actual == expected, "Missing live pair"
    excluded = matrix.exclusions(_CANDIDATE, _OFFLINE, _RUNS)
    assert set(excluded) == set(matrix.PRODUCT) - set(_LIVE), "Wrong exclusions"


@pytest.mark.parametrize(
    "receipts",
    [
        _RUNS * 2,
        _OFFLINE,
        tuple(
            r
            for r in _ALL_LIVE
            if (r.cell.consumer, r.cell.ingress) != ("ghillie", "on")
        ),
        tuple(
            r
            for r in _ALL_LIVE
            if (r.cell.suite, r.cell.mode) != ("smoke", "disposable")
        ),
        (dc.replace(_RUNS[0], candidate="2" * 64), *_RUNS[1:]),
        (dc.replace(_RUNS[0], outcome="blocked"), *_RUNS[1:]),
        (dc.replace(_RUNS[0], identifier=_RUNS[1].identifier), *_RUNS[1:]),
    ],
)
def test_incomplete_live(receipts: tuple[matrix.Receipt, ...]) -> None:
    """Refuse a partial, failed or mismatched live result."""
    with pytest.raises(ValueError, match="coverage"):
        matrix.exclusions(_CANDIDATE, _OFFLINE, receipts)


def test_missing_offline() -> None:
    """No live success substitutes for an unexecuted offline check."""
    with pytest.raises(ValueError, match="coverage"):
        matrix.exclusions(_CANDIDATE, _OFFLINE[1:], _RUNS)


def test_disposable_smoke() -> None:
    """All pairs can pass while one consumer lacks disposable smoke."""
    live = tuple(
        r
        for r in _ALL_LIVE
        if (r.cell.consumer, r.cell.suite, r.cell.mode)
        != ("episodic", "smoke", "disposable")
    )
    with pytest.raises(ValueError, match="coverage"):
        matrix.exclusions(_CANDIDATE, _OFFLINE, live)


def test_reused_cleanup() -> None:
    """Changing requested cleanup cannot authorize deleting a reused environment."""
    for cell in matrix.PRODUCT:
        expected = "retain" if cell.mode == "reused" else cell.cleanup
        assert cell.effective_cleanup == expected, "Unexpected cleanup authority"
