"""Require a target-bound, inventory-aware operator installer."""

import typing as typ

if typ.TYPE_CHECKING:
    from khufu.domain.operators import Observation, Operator


class OperatorInstaller(typ.Protocol):
    """Provide fresh observations and create-only installation under one lock."""

    def observe(self, operator: Operator) -> Observation | None:
        """Verify ownership and account for every rendered resource.

        For example, a missing CRD alongside a live controller is an error.
        Raise on uncertain absence, partial inventory or incomplete reads.

        Returns
        -------
        Observation | None
            All expected resources, or None only for complete absence.
        """
        ...

    def install(self, operator: Operator) -> None:
        """Record intent, recheck target and absence, install and record outcome.

        For example, refuse a concurrent installation without upgrading it.
        """
        ...
