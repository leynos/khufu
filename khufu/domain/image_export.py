"""Select the immutable platform image from an inspected archive.

Export links the terminal image build receipt to the exact local image and
archive contents. The import evaluator consumes this binding for every node
and rejects a changed archive even after a successful transport command.
"""

import dataclasses as dc
import enum
import re
import typing as typ

from khufu.domain.image_receipts import Phase
from khufu.domain.ledger import Digest

if typ.TYPE_CHECKING:
    from khufu.domain.image_receipts import ImageReceipt


class TransferFailure(enum.Enum):
    """Distinguish failures within one supervised archive reservation."""

    EXPORT = enum.auto()
    LOAD = enum.auto()
    RELEASE = enum.auto()


@dc.dataclass(slots=True)
class TransferStatus:
    """Keep the first transport failure separate from durable evidence."""

    first: TransferFailure | None = None


class ImageMismatchError(ValueError):
    """The supplied public evidence cannot establish an immutable mapping."""


@dc.dataclass(frozen=True, slots=True)
class Manifest:
    """One OCI platform descriptor and its independently resolved config ID."""

    platform: str
    digest: str
    config: str

    def describes(self, build: ImageReceipt) -> bool:
        """Check the selected descriptor against the immutable build outcome.

        Returns
        -------
        bool
            A full digest must describe the exact config on the built platform.
        """
        return all((
            build.phase is Phase.SUCCEEDED,
            self.config == build.identity,
            self.platform == build.platform,
            isinstance(self.digest, str)
            and re.fullmatch(r"sha256:[a-f0-9]{64}", self.digest),
        ))


@dc.dataclass(frozen=True, slots=True)
class Export:
    """Bind the frozen build to its local lookup and measured archive contents."""

    build: ImageReceipt
    name: str
    local_id: str
    archive: Digest
    manifests: tuple[Manifest, ...]
    selected: Manifest = dc.field(init=False)

    def __post_init__(self) -> None:
        """Resolve exactly one descriptor on the requested platform.

        Raises
        ------
        ImageMismatchError
            On stale, ambiguous or incomplete evidence.
        """
        if not all((
            self.build.phase is Phase.SUCCEEDED,
            self.name == self.build.name,
            self.local_id == self.build.identity,
            isinstance(self.archive, Digest),
            isinstance(self.manifests, tuple),
        )):
            msg = "Unverified source image"
            raise ImageMismatchError(msg)
        object.__setattr__(
            self, "selected", select_platform_manifest(self.build, self.manifests)
        )

    @property
    def reference(self) -> str:
        """Derive the repository-qualified immutable runtime reference.

        Returns
        -------
        str
            For example, a build tag becomes its repository plus manifest digest.
        """
        repository = self.name.rsplit(":", 1)[0]
        return f"{repository}@{self.selected.digest}"

    def check_archive(self, measured: Digest) -> None:
        """Compare a fresh digest immediately before importing the archive.

        Raises
        ------
        ImageMismatchError
            For example, a partial write no longer matches the complete file.
        """
        if measured != self.archive:
            msg = "Image archive changed"
            raise ImageMismatchError(msg)


def select_platform_manifest(
    build: ImageReceipt, manifests: tuple[Manifest, ...]
) -> Manifest:
    """Reject ambiguous platform entries even when their configs agree.

    Returns
    -------
    Manifest
        The one descriptor that can support the supplied build receipt.

    Raises
    ------
    ImageMismatchError
        On malformed or stale platform records.
    """
    choices = [entry for entry in manifests if entry.platform == build.platform]
    if len(choices) != 1:
        msg = "Missing or ambiguous platform selection"
        raise ImageMismatchError(msg)
    selected = choices[0]
    if not selected.describes(build):
        msg = "Invalid or stale platform manifest"
        raise ImageMismatchError(msg)
    return selected
