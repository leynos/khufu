"""Enumerate requested checks and verify executed coverage independently."""

import dataclasses as dc
import re
import typing as typ
from itertools import combinations, product, starmap

from tests.coexistence import CONSUMERS, require_evidence


class Cell(typ.NamedTuple):
    """Stable case identity including requested cleanup, never delete authority."""

    consumer: str
    suite: str
    ingress: str
    mode: str
    cleanup: str

    @property
    def effective_cleanup(self) -> str:
        """Protect an existing environment regardless of the requested policy.

        Returns
        -------
        str
            For example, retain-never applies only to disposable environments.
        """
        return "retain" if self.mode == "reused" else self.cleanup


PRODUCT = tuple(
    starmap(
        Cell,
        product(
            CONSUMERS,
            ("contract", "smoke"),
            ("off", "on"),
            ("disposable", "reused"),
            ("retain-on-failure", "retain-never"),
        ),
    )
)


@dc.dataclass(frozen=True, slots=True)
class Receipt:
    """One case observation from a trusted runner, without application output."""

    cell: Cell
    execution: str
    candidate: str
    identifier: str
    outcome: str


def _pairs(cell: Cell) -> set[tuple[tuple[int, str], tuple[int, str]]]:
    """Distinguish factors by position even if two labels happen to match.

    Returns
    -------
    set
        All pairs, for example consumer against requested cleanup.
    """
    return set(combinations(enumerate(cell), 2))


_ALL = set().union(*map(_pairs, PRODUCT))


def select() -> tuple[Cell, ...]:
    """Seed required disposable smoke runs and greedily cover remaining pairs.

    Returns
    -------
    tuple[Cell, ...]
        A deterministic subset, for example including Ghillie smoke.
    """
    chosen = [
        Cell(app, "smoke", "off", "disposable", "retain-on-failure")
        for app in CONSUMERS
    ]
    missing = _ALL.difference(*map(_pairs, chosen))
    while missing:
        row = max(PRODUCT, key=lambda cell: len(_pairs(cell) & missing))
        chosen.append(row)
        missing.difference_update(_pairs(row))
    return tuple(chosen)


def _observed(
    receipts: tuple[Receipt, ...], candidate: str, execution: str
) -> set[Cell]:
    """Compare every receipt with the external candidate.

    Returns
    -------
    set[Cell]
        Valid cases in one channel, for example offline only.
    """
    found = set()
    for receipt in receipts:
        require_evidence(receipt.execution == execution)
        require_evidence(receipt.candidate == candidate)
        require_evidence(receipt.outcome == "passed")
        require_evidence(receipt.cell in PRODUCT)
        require_evidence(receipt.cell not in found)
        found.add(receipt.cell)
    return found


def exclusions(
    candidate: str, offline: tuple[Receipt, ...], live: tuple[Receipt, ...]
) -> tuple[Cell, ...]:
    """Return all omitted live cases only after verifying both channels.

    Returns
    -------
    tuple[Cell, ...]
        Cases without live proof, for example an unselected ingress mode.
    """
    require_evidence(re.fullmatch(r"[a-f0-9]{64}", candidate))
    identifiers = {r.identifier.strip() for r in (*offline, *live)}
    require_evidence("" not in identifiers)
    require_evidence(len(identifiers) == len(offline) + len(live))
    require_evidence(_observed(offline, candidate, "offline") == set(PRODUCT))
    actual = _observed(live, candidate, "live")
    require_evidence(set().union(*map(_pairs, actual)) == _ALL)
    smoke = {
        row.consumer
        for row in actual
        if row.mode == "disposable" and row.suite == "smoke"
    }
    require_evidence(smoke == set(CONSUMERS))
    return tuple(row for row in PRODUCT if row not in actual)
