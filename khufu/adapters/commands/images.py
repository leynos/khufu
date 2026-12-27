"""Typed rootless Podman build and identity queries in the existing catalogue."""

import os
import re
import typing as typ

from khufu.adapters.commands import _podman

if typ.TYPE_CHECKING:
    from pathlib import Path

    import cuprum

    from khufu.domain.images import ImagePlan


def _check(plan: ImagePlan) -> None:
    """Reject root execution and non-canonical image names.

    Raises
    ------
    ValueError
        No remote connection or rootful fallback is permitted.
    """
    if not os.geteuid() or any(
        os.environ.get(k) for k in ("CONTAINER_HOST", "CONTAINER_CONNECTION")
    ):
        msg = "Local rootless Podman required"
        raise ValueError(msg)
    if not re.fullmatch(r"[0-9a-f]{32}", plan.nonce):
        msg = "Invalid image reservation"
        raise ValueError(msg)


def image_build(plan: ImagePlan, stage: Path) -> cuprum.SafeCmd:
    """Construct a no-pull build against the verified stage.

    Returns
    -------
    cuprum.SafeCmd
        Podman build with an attempt-specific identity file.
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
    """
    _check(plan)
    return _podman(
        "--remote=false", "image", "inspect", "--format", "{{.Id}}", plan.name
    )
