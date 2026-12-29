"""Reserve private image inputs and coordinate a verified Podman handoff.

Use image_snapshot for the selected records and commands.images for the
catalogue and image identity. A worker owns each reservation exclusively.
"""

import dataclasses as dc
import os
import shutil
import typing as typ
import uuid

from khufu.adapters import image_ignore, image_snapshot
from khufu.adapters.commands import images
from khufu.adapters.image_declaration import argument_digest, local_tag
from khufu.domain.images import (
    BuildFailedError,
    ImagePlan,
    Inputs,
    PostBuildDriftError,
    StaleBuildError,
)

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from pathlib import Path


@dc.dataclass(frozen=True, slots=True)
class Frozen:
    """A private build reservation. Never serialize its filesystem locations."""

    source: Path
    stage: Path
    plan: ImagePlan

    @property
    def archive(self) -> Path:
        """Reserve without exporting an archive.

        Returns
        -------
        Path
            Job-private future destination.
        """
        return self.stage.parent / "image.tar"

    def verify(self) -> None:
        """Recompute both fingerprints without replacing either input.

        Invalid recipe or ignore rules propagate ValueError. Unreadable
        inputs propagate OSError with their original failure context.

        Raises
        ------
        StaleBuildError
            For drift or a changed reservation.
        """
        expected = self.plan.fingerprint
        reservation = self.stage.parent.name, self.stage.resolve(), self.stage.name
        if reservation != (self.plan.nonce, self.stage, expected):
            msg = "Build reservation changed"
            raise StaleBuildError(msg)
        settings = self.plan.parameters
        if (self.plan.name, self.plan.argument_digest) != (
            local_tag(self.plan.nonce),
            argument_digest(settings),
        ):
            msg = "Build declaration changed"
            raise StaleBuildError(msg)
        actual = (
            image_snapshot.digest(self.source, settings, staged=False),
            image_snapshot.digest(self.stage, settings, staged=True),
        )
        if actual != (expected, expected):
            msg = "Build input changed"
            raise StaleBuildError(msg)

    def _verify_after_dispatch(self) -> None:
        """Distinguish late drift when a command may already have run.

        Raises
        ------
        PostBuildDriftError
            The completed command no longer matches the plan.
        """
        try:
            self.verify()
        except StaleBuildError as exc:
            raise PostBuildDriftError(*exc.args) from exc

    def build(self) -> str:
        """Run one verified build and independently confirm its local ID.

        Returns
        -------
        str
            Canonical image ID.

        Input or ID reads propagate OSError. Invalid process settings and
        status propagate ValueError. An unconfirmed ID raises RuntimeError.

        Raises
        ------
        StaleBuildError
            The reservation already holds a result.
        PostBuildDriftError
            The command ran but inputs changed before verification.
        BuildFailedError
            Podman returned a definite non-zero status.

        """
        iid = self.stage.parent / "iid"
        if os.path.lexists(iid):
            msg = "Build reservation already contains an identity"
            raise StaleBuildError(msg)
        before = image_snapshot.changes(self.stage)
        self.verify()
        command = images.image_build(self.plan, self.stage)
        images.require_local()
        result = command.run_sync(capture=False)
        if before != image_snapshot.changes(self.stage):
            msg = "Build stage changed during execution"
            raise PostBuildDriftError(msg)
        self._verify_after_dispatch()
        if result.exit_code:
            raise BuildFailedError(result.exit_code)
        return images.verify_identity(self.plan, iid)


@dc.dataclass(frozen=True, slots=True)
class _Allocation:
    """Bind the reservation allocator and its optional first-copy release."""

    allocate: cabc.Callable[[], uuid.UUID]
    release: cabc.Callable[[], None] | None = None


def freeze(
    source: Path,
    workspace: Path,
    settings: Inputs,
    *,
    allocate: cabc.Callable[[], uuid.UUID] = uuid.uuid4,
) -> Frozen:
    """Create one private reservation outside the source tree.

    Returns
    -------
    Frozen
        A verified staged plan for one asynchronous job.
    """
    return _freeze(source, workspace, settings, _Allocation(allocate))


def _freeze(
    source: Path,
    workspace: Path,
    settings: Inputs,
    reservation: _Allocation,
) -> Frozen:
    """Share the exact copier and verifier with the supervised child.

    Returns
    -------
    Frozen
        One verified reservation after any required acknowledgement.

    Raises
    ------
    ValueError
        The workspace would contaminate the build context.
    """
    source = source.resolve(strict=True)
    workspace = workspace.resolve(strict=True)
    if workspace.is_relative_to(source):
        msg = "Workspace inside context"
        raise ValueError(msg)
    owner = workspace / reservation.allocate().hex
    owner.mkdir(mode=0o700)
    complete = False
    try:
        temporary = owner / "pending"
        temporary.mkdir(mode=0o700)
        rules, required = image_ignore.rules(source, settings, image_snapshot.read_file)
        image_snapshot.copy_entries(
            temporary,
            image_snapshot.entries(source, rules, required),
            release_after_first_copy=reservation.release,
        )
        digest = image_snapshot.digest(temporary, settings, staged=True)
        frozen = Frozen(
            source,
            temporary.rename(owner / digest),
            ImagePlan(
                digest,
                owner.name,
                settings,
                local_tag(owner.name),
                argument_digest(settings),
            ),
        )
        frozen.verify()
        complete = True
        return frozen
    finally:
        if not complete and reservation.release is None:
            shutil.rmtree(owner)
