"""Finite local image transport effects for a supervised worker.

The worker must guard each dispatch against a fresh authenticated target.
Neither kind's exit status nor the cluster name proves ownership or readiness.
"""

import asyncio
import typing as typ

import cuprum

from khufu.adapters.commands import _LABEL, _kind, _podman, images
from khufu.domain.image_export import ImageMismatchError
from khufu.domain.image_nodes import unique

if typ.TYPE_CHECKING:
    from pathlib import Path

    from khufu.domain.image_nodes import Node
    from khufu.domain.images import ImagePlan


async def inspect(plan: ImagePlan, expected: str) -> None:
    """Check the current tag before exporting, even on a warm host.

    Raises
    ------
    ImageMismatchError
        A failed lookup or changed image cannot authorize export.
    """
    async with asyncio.timeout(30):
        images.require_local()
        result = await images.inspect_image(plan).run()
    local = (result.stdout or "").strip().removeprefix("sha256:")
    if result.exit_code != 0 or "sha256:" + local != expected:
        msg = "Local build changed"
        raise ImageMismatchError(msg)


async def save(plan: ImagePlan, path: Path) -> None:
    """Write a single named image into the pre-created private file.

    Raises
    ------
    ImageMismatchError
        The engine did not complete the export.
    """
    images._check(plan)
    command = _podman(
        "--remote=false",
        "save",
        "--quiet",
        "--format",
        "oci-archive",
        "--output",
        str(path),
        plan.name,
    )
    async with asyncio.timeout(300):
        images.require_local()
        result = await command.run(capture=False)
    if result.exit_code != 0:
        msg = "Image export failed"
        raise ImageMismatchError(msg)


async def load(plan: ImagePlan, path: Path, cluster: str, node: Node) -> bool:
    """Load one node only. Never retry a failed load through a registry.

    Returns
    -------
    bool
        Command success only, requiring independent runtime inspection.

    Raises
    ------
    ImageMismatchError
        An unsafe selector cannot reach kind.
    """
    images._check(plan)
    if not all((
        _LABEL.fullmatch(cluster),
        unique((node,)),
        node.name.startswith(cluster + "-"),
    )):
        msg = "Invalid image target"
        raise ImageMismatchError(msg)
    command = _kind(
        "load",
        "image-archive",
        str(path),
        "--name",
        cluster,
        "--nodes",
        node.name,
        "--quiet",
    )
    context = cuprum.ExecutionContext(env={"KIND_EXPERIMENTAL_PROVIDER": "podman"})
    async with asyncio.timeout(120):
        images.require_local()
        result = await command.run(context=context, capture=False)
    return result.exit_code == 0
