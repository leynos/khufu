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
from khufu.domain.images import (
    BuildFailedError,
    ImagePlan,
    Inputs,
    StaleBuildError,
    fingerprint,
)

if typ.TYPE_CHECKING:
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
        actual = (
            image_snapshot.digest(self.source, settings, staged=False),
            image_snapshot.digest(self.stage, settings, staged=True),
        )
        if actual != (expected, expected):
            msg = "Build input changed"
            raise StaleBuildError(msg)

    def build(self) -> str:
        """Run one verified build and independently confirm its local ID.

        Returns
        -------
        str
            Canonical image ID.

        Raises
        ------
        StaleBuildError
            The reservation already holds a result or the stage changed.
        BuildFailedError
            Podman returned a definite non-zero status.
        """
        command = images.image_build(self.plan, self.stage)
        iid = self.stage.parent / "iid"
        if os.path.lexists(iid):
            raise StaleBuildError
        before = image_snapshot.changes(self.stage)
        self.verify()
        result = command.run_sync(capture=False)
        if before != image_snapshot.changes(self.stage):
            msg = "Build stage changed during execution"
            raise StaleBuildError(msg)
        self.verify()
        if result.exit_code:
            raise BuildFailedError(result.exit_code)
        return images.verify_identity(self.plan, iid)


def freeze(source: Path, workspace: Path, settings: Inputs) -> Frozen:
    """Create one private reservation outside the source tree.

    Returns
    -------
    Frozen
        A verified staged plan for one asynchronous job.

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
    owner = workspace / uuid.uuid4().hex
    owner.mkdir(mode=0o700)
    complete = False
    try:
        temporary = owner / "pending"
        temporary.mkdir()
        rules = image_ignore.rules(source, settings, image_snapshot.read_file)
        entries = image_snapshot.entries(source, rules)
        digest = fingerprint(
            settings, rules, image_snapshot.copy_entries(temporary, entries)
        )
        frozen = Frozen(
            source,
            temporary.rename(owner / digest),
            ImagePlan(digest, owner.name, settings),
        )
        frozen.verify()
        complete = True
        return frozen
    finally:
        if not complete:
            shutil.rmtree(owner)
