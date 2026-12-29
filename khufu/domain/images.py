"""Canonical version-one build records and independent image identities.

Fingerprint the selected inputs and bind the planned arguments to an attempt.
Keep the resulting image identity separate so a matching plan cannot stand in
for evidence of a successful build.
"""

import dataclasses as dc
import hashlib
import re
import typing as typ
from pathlib import PurePosixPath

from khufu.domain.ledger import Digest

if typ.TYPE_CHECKING:
    import collections.abc as cabc


_MAX_EXIT_CODE = 255


class BuildFailedError(RuntimeError):
    """Report a definitive engine failure without retaining command output."""

    def __init__(self, exit_code: int) -> None:
        """Keep only an ordinary process exit, for example Podman status 125.

        Raises
        ------
        ValueError
            A signal or missing status cannot establish a definite failure.
        """
        if not 1 <= exit_code <= _MAX_EXIT_CODE:
            msg = "Unconfirmed build exit"
            raise ValueError(msg)
        super().__init__("Image build failed")
        self.exit_code = exit_code


class StaleBuildError(ValueError):
    """Refuse execution when either source no longer matches the plan."""


class PostBuildDriftError(StaleBuildError):
    """The stage or original inputs changed after Podman dispatch."""


class IdentityUnavailableError(RuntimeError):
    """Independent inspection did not establish the build identity."""


class IdentityMismatchError(RuntimeError):
    """The inspected image differs from the original build result."""


@dc.dataclass(frozen=True, slots=True)
class Inputs:
    """Explicit target platform, relative recipe path and public build options."""

    platform: str
    recipe: str
    arguments: tuple[tuple[str, str], ...] = ()

    def __post_init__(self) -> None:
        """Reject ambiguous paths and externally supplied flags.

        Raises
        ------
        ValueError
            For malformed parameters.
        """
        path = PurePosixPath(self.recipe)
        if any((
            path.is_absolute(),
            not path.name,
            ".." in path.parts,
            str(path) != self.recipe,
        )):
            msg = "Expected a relative recipe"
            raise ValueError(msg)
        if not re.fullmatch(r"linux/[a-z0-9_]+(?:/v[0-9]+)?", self.platform):
            msg = "Expected a Linux platform"
            raise ValueError(msg)
        _arguments(self.arguments)


def _arguments(arguments: tuple[tuple[str, str], ...]) -> None:
    """Reject duplicate or malformed public options.

    Raises
    ------
    ValueError
        If any option is ambiguous.
    """
    if len(dict(arguments)) != len(arguments):
        msg = "Duplicate build argument"
        raise ValueError(msg)
    for key, value in arguments:
        if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", key) or "\0" in value:
            msg = "Malformed build option"
            raise ValueError(msg)


@dc.dataclass(frozen=True, slots=True)
class Entry:
    """One normalized input, retaining file bytes or the literal link target."""

    path: str
    kind: str
    mode: int
    payload: bytes = b""


@dc.dataclass(frozen=True, slots=True)
class ImagePlan:
    """Build identity before an image exists. No private stage path is public."""

    fingerprint: str
    nonce: str
    parameters: Inputs
    name: str
    argument_digest: Digest

    @property
    def attempt(self) -> Digest:
        """Identify the reservation across interruptions.

        Returns
        -------
        Digest
            Stable identity for this one attempt.
        """
        return Digest.of(self.name.encode())


def fingerprint(settings: Inputs, rules: bytes, entries: cabc.Iterable[Entry]) -> str:
    """Hash ordered, length-framed records without concatenation ambiguity.

    Returns
    -------
    str
        Lowercase SHA-256 independent of the job and temporary path.
    """
    digest = hashlib.sha256(b"khufu-build-v1\0")

    def frame(*fields: bytes) -> None:
        """Prefix each field with its unsigned network-order byte count."""
        for data in fields:
            digest.update(len(data).to_bytes(8, "big"))
            digest.update(data)

    frame(settings.platform.encode(), settings.recipe.encode(), rules)
    for name, value in sorted(settings.arguments):
        frame(b"arg", name.encode(), value.encode())
    for item in entries:
        frame(
            b"entry",
            item.path.encode(),
            item.kind.encode(),
            item.mode.to_bytes(4, "big"),
            item.payload,
        )
    return digest.hexdigest()
