"""Translate required validation outcomes to the shared shell taxonomy."""

import typing as typ

from khufu.domain.runs import Outcome, assess
from khufu.schemas.envelope import Exit

if typ.TYPE_CHECKING:
    import collections.abc as cabc

    from khufu.domain.checks import Check


def validation_exit(
    ordered: tuple[Check, ...], receipts: cabc.Mapping[str, Outcome]
) -> Exit:
    """Classify a validation stage after the worker finishes collecting results.

    Returns
    -------
    Exit
        For example, an absent required executable yields VALIDATION_FAILED.
    """
    results = assess(ordered, receipts)
    if any(
        item.required and results[item.identifier] is not Outcome.PASSED
        for item in ordered
    ):
        return Exit.VALIDATION_FAILED
    return Exit.SUCCESS
