"""Typed rootless Podman build and identity queries in the existing catalogue.

Keep the local engine checks beside the command builders. A completed build
still needs independent inspection before its result can become evidence.
"""

import dataclasses as dc
import os
import re
import typing as typ

from khufu.adapters.commands import _podman
from khufu.adapters.image_declaration import local_tag
from khufu.adapters.image_snapshot import read_file
from khufu.domain.images import IdentityMismatchError, IdentityUnavailableError

if typ.TYPE_CHECKING:
    from pathlib import Path

    import cuprum

    from khufu.domain.images import ImagePlan


@dc.dataclass(frozen=True, slots=True)
class LocalEngine:
    """Represent one live process observation, never reusable authorization."""

    uid: int
    _: dc.KW_ONLY
    remote: bool


def _validate_local(process: LocalEngine) -> None:
    """Reject a remote connection or a rootful process.

    Raises
    ------
    ValueError
        For example, UID zero cannot build even with no connection override.
    """
    if process.uid == 0 or process.remote:
        msg = "Local rootless Podman required"
        raise ValueError(msg)


def sample_local_engine() -> LocalEngine:
    """Read fresh process settings without retaining any connection strings.

    Returns
    -------
    LocalEngine
        The effective UID and whether either remote setting is non-empty.
    """
    remote = any(os.environ.get(k) for k in ("CONTAINER_HOST", "CONTAINER_CONNECTION"))
    return LocalEngine(os.geteuid(), remote=remote)


def require_local() -> None:
    """Check current identity at each process boundary, including inspection.

    Raises (from _validate_local)
    ------
    ValueError
        No remote connection or rootful fallback is permitted.
    """
    _validate_local(sample_local_engine())


def _check(plan: ImagePlan) -> None:
    """Check the declarative tag without observing process state.

    Raises
    ------
    ValueError
        A malformed nonce cannot identify a private build.
    """
    if not re.fullmatch(r"[0-9a-f]{32}", plan.nonce) or plan.name != local_tag(
        plan.nonce
    ):
        msg = "Invalid image reservation"
        raise ValueError(msg)


def image_build(plan: ImagePlan, stage: Path) -> cuprum.SafeCmd:
    """Construct a no-pull build against the verified stage.

    Returns
    -------
    cuprum.SafeCmd
        Podman build with an attempt-specific identity file.

    Malformed reservation nonces propagate ValueError.
    """
    _check(plan)
    settings = plan.parameters
    options = [f"--build-arg={k}={v}" for k, v in sorted(settings.arguments)]
    return _podman(
        "--remote=false",
        "build",
        "--pull=never",
        "--platform",
        settings.platform,
        "--file",
        str(stage / settings.recipe),
        "--tag",
        plan.name,
        "--iidfile",
        str(stage.parent / "iid"),
        *options,
        str(stage),
    )


def inspect_image(plan: ImagePlan) -> cuprum.SafeCmd:
    """Select the actual local image by its complete tag.

    Returns
    -------
    cuprum.SafeCmd
        A local metadata query.

    Malformed reservation nonces propagate ValueError.
    """
    _check(plan)
    return _podman(
        "--remote=false", "image", "inspect", "--format", "{{.Id}}", plan.name
    )


def verify_identity(plan: ImagePlan, iid: Path) -> str:
    """Compare the image ID file with an independent tagged-image lookup.

    Returns
    -------
    str
        Canonical sha256 identifier.

    Identity file reads propagate OSError. Invalid encoding, process
    context or reservation nonces propagate ValueError.

    Raises
    ------
    IdentityUnavailableError
        The build ID or independent inspection is unavailable.
    IdentityMismatchError
        The local tag resolves to another image.
    """
    identity = read_file(iid).decode("ascii").strip().removeprefix("sha256:")
    require_local()
    check = inspect_image(plan).run_sync()
    if not re.fullmatch(r"[0-9a-f]{64}", identity) or check.exit_code:
        msg = "Unconfirmed build identity"
        raise IdentityUnavailableError(msg)
    if identity != (check.stdout or "").strip().removeprefix("sha256:"):
        msg = "Image identity mismatch"
        raise IdentityMismatchError(msg)
    return "sha256:" + identity
