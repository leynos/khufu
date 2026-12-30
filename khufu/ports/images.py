"""Image effects required by a durable build step.

Give the worker access to a frozen plan, verification and execution without
exposing private staging paths or the lifetime of the copier.
"""

import typing as typ

if typ.TYPE_CHECKING:
    from khufu.domain.images import ImagePlan


class FrozenBuild(typ.Protocol):
    """Verify planned content and return a separately observed image ID."""

    @property
    def plan(self) -> ImagePlan:
        """The public build declaration.

        Returns
        -------
        ImagePlan
            The immutable intent.
        """
        ...

    def verify(self) -> None:
        """Refuse changed inputs before entering the effect boundary."""
        ...

    def build(self) -> str:
        """Repeat verification and submit one local build.

        Returns
        -------
        str
            Verified image ID.

        Raises
        ------
        BuildFailedError
            A definite non-zero process exit. Other exceptions leave the
            outcome unconfirmed.
        """
        ...
