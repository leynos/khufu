"""Read only public Podman node facts for a supervised creation.

These projections cannot establish the platform manifest or authorize use.
"""

import dataclasses as dc
import typing as typ

from khufu.adapters.commands import _podman, node_projection, node_transport
from khufu.adapters.commands.creation import current_worker
from khufu.adapters.commands.node_host import Host
from khufu.adapters.commands.worker_tools import identities
from khufu.domain import bootstrap

if typ.TYPE_CHECKING:
    from khufu.domain.environment import Creation

_CONTAINER = "{{.Id}} {{.Image}} {{.ImageDigest}}"
_IMAGE = "{{.Id}} {{.Digest}} {{.Os}}/{{.Architecture}} {{json .RepoDigests}}"


@dc.dataclass(frozen=True, slots=True)
class NodeFacts:
    """Podman observations only, with no inference about readiness."""

    container_id: str
    config_id: str
    reported_digest: str
    platform: str
    repository_pin: str


async def inspect_node(request: Creation, origin: bootstrap.Origin) -> NodeFacts:
    """Observe the exact container and the image it references.

    Returns
    -------
    NodeFacts
        For example, a pin appearing second still matches.

    Notes
    -----
    bootstrap.TargetMismatchError propagates on absent, ambiguous or
    inconsistent evidence. Its cause keeps the fixed refusal category. The
    composing caller reports that category, because only it knows the job.
    """
    host = Host(current_worker, identities, _podman)
    return await _inspect(request, origin, host)


async def _inspect(
    request: Creation, origin: bootstrap.Origin, host: Host
) -> NodeFacts:
    """Read and compare both projections through the supplied host.

    Returns
    -------
    NodeFacts
        Observations that agree with the request and the attributed container.

    Raises
    ------
    bootstrap.TargetMismatchError
        On any refusal, chained to the original error.
    """
    bootstrap.require_origin(origin)
    try:
        return await _observe(request, origin, host)
    except (OSError, ValueError, RecursionError) as error:
        msg = "Cannot establish node identity"
        raise bootstrap.TargetMismatchError(msg) from error


async def _observe(
    request: Creation, origin: bootstrap.Origin, host: Host
) -> NodeFacts:
    """Match the container before querying the image that it names.

    Returns
    -------
    NodeFacts
        The verified identity, for example with the frozen repository pin.

    Raises
    ------
    node_transport.RefusalError
        If Podman reports another container.
    """
    uid, platform = origin.backend.uid, request.platform
    container = origin.created_container
    first = await host.read(
        uid, platform, "container", "inspect", "--format", _CONTAINER, container
    )
    observed, config, digest = node_projection.container(first)
    if observed != container:
        raise node_transport.RefusalError("identity")
    second = await host.read(
        uid, platform, "image", "inspect", "--format", _IMAGE, config
    )
    bootstrap.require_image(request, config, digest, node_projection.image(second))
    return NodeFacts(container, config, digest, platform, request.repository_pin)
