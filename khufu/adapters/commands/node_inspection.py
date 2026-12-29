"""Read only public Podman node facts for a supervised creation.

These projections cannot establish the platform manifest or authorize use.
"""

import asyncio
import dataclasses as dc
import typing as typ

from khufu.adapters.commands import _podman, node_projection, node_transport
from khufu.adapters.commands.creation import current_worker
from khufu.adapters.commands.creation_host import check_worker
from khufu.adapters.commands.creation_window import ByteSink
from khufu.adapters.commands.worker_tools import identities
from khufu.domain import bootstrap

if typ.TYPE_CHECKING:
    import cuprum

    from khufu.domain.environment import Creation

_LIMIT = 16384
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


async def _read(uid: int, platform: str, kind: str, identifier: str) -> str:
    """Read one bounded projection in the verified local worker.

    Returns
    -------
    str
        One bounded projection, for example the container identity.
    """

    def prepare() -> cuprum.SafeCmd:
        """Revalidate the worker immediately before building each command.

        Returns
        -------
        cuprum.SafeCmd
            A local inspection addressing the full identifier.

        Raises
        ------
        node_transport.RefusalError
            For example, a changed account cannot perform the next read.
        """
        worker = current_worker()
        check_worker(worker)
        if uid != worker.account.uid or platform != worker.platform:
            raise node_transport.RefusalError("worker")
        identities(uid, worker.search_path)
        template = _CONTAINER if kind == "container" else _IMAGE
        return _podman(
            "--remote=false", kind, "inspect", "--format", template, identifier
        )

    return await node_transport.read(prepare, ByteSink, asyncio.timeout(5), _LIMIT)


async def inspect_node(request: Creation, origin: bootstrap.Origin) -> NodeFacts:
    """Observe the exact container and the image it references.

    Returns
    -------
    NodeFacts
        For example, a pin appearing second still matches.

    Raises
    ------
    bootstrap.TargetMismatchError
        On absent, ambiguous or inconsistent evidence.
    """
    bootstrap.require_origin(origin)
    uid = origin.backend.uid
    container = origin.created_container
    try:
        platform = request.platform
        first = await _read(uid, platform, "container", container)
        observed, config, digest = node_projection.container(first)
        if observed == container:
            second = await _read(uid, platform, "image", config)
            bootstrap.require_image(
                request, config, digest, node_projection.image(second)
            )
            return NodeFacts(
                container, config, digest, platform, request.repository_pin
            )
    except node_transport.RefusalError as error:
        msg = "Cannot establish node identity"
        raise bootstrap.TargetMismatchError(msg) from error
    except OSError, ValueError, RecursionError:
        pass
    msg = "Cannot establish node identity"
    raise bootstrap.TargetMismatchError(msg)
