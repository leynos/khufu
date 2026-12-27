"""Image effects required by a durable build step."""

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

    def build(self) -> str | None:
        """Repeat verification and submit one local build.

        Concrete Podman failures raise BuildFailedError with the exit status.

        Returns
        -------
        str | None
            Verified image ID or a definitive command failure.
        """
        ...
