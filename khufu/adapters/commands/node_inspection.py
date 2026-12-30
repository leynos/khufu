"""Read only public Podman node facts for a supervised creation.

These projections cannot establish the platform manifest or authorize use.
"""

import asyncio
import dataclasses as dc
import json
import re
import typing as typ

from khufu.adapters import client_document, private_kubeconfig, trust_anchor
from khufu.adapters.commands import (
    _namespace_args,
    _podman,
    node_projection,
    node_transport,
)
from khufu.adapters.commands.creation import current_worker
from khufu.adapters.commands.creation_host import check_worker
from khufu.adapters.commands.creation_window import ByteSink
from khufu.adapters.commands.worker_tools import identities
from khufu.domain import bootstrap
from khufu.domain.environment import Creation
from khufu.schemas.envelope import Failure

if typ.TYPE_CHECKING:
    import collections.abc as cabc

    import cuprum

    from khufu.adapters.commands import ClusterTarget


_LIMIT = 16384
_CONTAINER = "{{.Id}} {{.Image}} {{.ImageDigest}}"
_IMAGE = "{{.Id}} {{.Digest}} {{.Os}}/{{.Architecture}} {{json .RepoDigests}}"
_ROUTE = (
    "{{.Id}} {{.Image}} {{.State.Running}} {{.State.Paused}} "
    '{{json (index .HostConfig.PortBindings "6443/tcp")}} '
    '{{json (index .NetworkSettings.Ports "6443/tcp")}}'
)
_PROJECTIONS = {
    "container": ("container", _CONTAINER),
    "image": ("image", _IMAGE),
    "route": ("container", _ROUTE),
}


@dc.dataclass(frozen=True, slots=True)
class NodeFacts:
    """Podman observations only, with no inference about readiness."""

    container_id: str
    config_id: str
    reported_digest: str
    platform: str
    repository_pin: str


def _arguments(kind: str | Creation, identifier: str) -> tuple[str, ...]:
    """Project a closed set of worker observations.

    Returns
    -------
    tuple[str,...]
        For example, the admin context comes from the creation request.
    """
    if isinstance(kind, Creation):
        query = _namespace_args(
            "/etc/kubernetes/admin.conf",
            f"kubernetes-admin@{kind.environment_id}",
            "kube-system",
            uid_only=True,
        )
        return ("exec", identifier, "kubectl", *query)
    if kind == "ca":
        return ("exec", identifier, "cat", "/etc/kubernetes/pki/ca.crt")
    resource, template = _PROJECTIONS[kind]
    return (resource, "inspect", "--format", template, identifier)


async def _read(uid: int, platform: str, kind: str | Creation, identifier: str) -> str:
    """Read a node projection.

    Returns
    -------
    str
        For example, the recorded container ID from local Podman.
    """
    return await _capture(
        uid, platform, lambda: _podman("--remote=false", *_arguments(kind, identifier))
    )


async def _capture(
    uid: int, platform: str, command: cabc.Callable[[], cuprum.SafeCmd]
) -> str:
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
        return command()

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


def _single_record(line: str, prefix: str) -> bool:
    """Check identity before decoding projected JSON.

    Returns
    -------
    bool
        False for an extra record, even if its identity also matches.
    """
    return line.startswith(prefix) and re.fullmatch(r"[ -~]+\n", line) is not None


def _fields(pairs: list[tuple[str, object]]) -> dict[str, object]:
    """Retain unique fields when decoding a binding.

    Returns
    -------
    dict[str,object]
        One value per key regardless of order.

    Raises
    ------
    ValueError
        For example, two HostIp fields cannot establish a single address.
    """
    fields = dict(pairs)
    if len(fields) != len(pairs):
        msg = "Ambiguous port binding"
        raise ValueError(msg)
    return fields


def _binding(configured: object) -> str | None:
    """Compare one Podman binding with the private client grammar.

    Returns
    -------
    str | None
        For example, binding a wildcard address cannot select a route.
    """
    match configured:
        case [{"HostIp": "127.0.0.1", "HostPort": str() as port, **extra}] if not extra:
            server = f"https://127.0.0.1:{port}"
            client_document.require_endpoint(server)
            return server
        case _:
            return None


def _route(facts: NodeFacts, line: str) -> str | None:
    """Require one identical configured and observed loopback binding.

    Returns
    -------
    str | None
        For example, a stopped node has no usable route.
    """
    prefix = f"{facts.container_id} {facts.config_id} true false "
    if not _single_record(line, prefix):
        return None
    decoder = json.JSONDecoder(object_pairs_hook=_fields)
    configured, end = decoder.raw_decode(line, len(prefix))
    if line[end : end + 1] != " ":
        return None
    observed, stop = decoder.raw_decode(line, end + 1)
    if stop != len(line) - 1 or configured != observed:
        return None
    return _binding(configured)


async def inspect_route(
    request: Creation,
    origin: bootstrap.Origin,
    target: ClusterTarget,
    inherited: cabc.Mapping[str, str],
) -> str | Failure:
    """Compare a selected private endpoint to fresh local node evidence.

    Returns
    -------
    str | Failure
        The exact URL, or a selection failure before probing Podman.

    A changed config invalidates even a matching port and propagates
    bootstrap.TargetMismatchError from the route check.
    """
    endpoint = private_kubeconfig.select_endpoint(
        target, inherited, context=f"kind-{request.environment_id}"
    )
    if isinstance(endpoint, Failure):
        return endpoint
    await _verified_route(request, origin, endpoint)
    return endpoint


async def _verified_route(
    request: Creation, origin: bootstrap.Origin, endpoint: str
) -> NodeFacts:
    """Retain the attributed node for subsequent checks in this observation.

    Returns
    -------
    NodeFacts
        For example, the full ID checked against both route projections.

    Raises
    ------
    bootstrap.TargetMismatchError
        On uncertain or contradictory evidence.
    """
    facts = await inspect_node(request, origin)
    try:
        line = await _read(
            origin.backend.uid, facts.platform, "route", facts.container_id
        )
        if _route(facts, line) == endpoint:
            return facts
    except node_transport.RefusalError as error:
        msg = "Cannot establish node route"
        raise bootstrap.TargetMismatchError(msg) from error
    except OSError, ValueError, RecursionError:
        pass
    msg = "Cannot establish node route"
    raise bootstrap.TargetMismatchError(msg)


async def inspect_ca(
    request: Creation,
    origin: bootstrap.Origin,
    target: ClusterTarget,
    inherited: cabc.Mapping[str, str],
) -> str | Failure:
    """Compare the public anchor from the selected client and attributed node.

    Returns
    -------
    str | Failure
        A shared DER digest or a selector failure before the first command.
        For example, a replacement anchor invalidates a matching route.
    """
    selected = private_kubeconfig.select_anchor(
        target, inherited, context=f"kind-{request.environment_id}"
    )
    if isinstance(selected, Failure):
        return selected
    return await _verified_ca(request, origin, selected)


async def _verified_ca(
    request: Creation, origin: bootstrap.Origin, selected: client_document.Selection
) -> str:
    """Compare the private selection with the public node certificate.

    Returns
    -------
    str
        The matching certificate fingerprint.

    Raises
    ------
    bootstrap.TargetMismatchError
        For example, the node presented a different certificate.
    """
    facts = await _verified_route(request, origin, selected.endpoint)
    try:
        observed = await _read(
            origin.backend.uid, facts.platform, "ca", facts.container_id
        )
        if trust_anchor.fingerprint(observed.encode("latin-1")) == selected.fingerprint:
            return selected.fingerprint
    except node_transport.RefusalError as error:
        msg = "Cannot establish node trust anchor"
        raise bootstrap.TargetMismatchError(msg) from error
    except OSError, ValueError:
        pass
    msg = "Cannot establish node trust anchor"
    raise bootstrap.TargetMismatchError(msg)


async def inspect_admin(
    request: Creation,
    origin: bootstrap.Origin,
    target: ClusterTarget,
    inherited: cabc.Mapping[str, str],
) -> bootstrap.Administrator | Failure:
    """Observe the marker through the attributed node's kubeadm client.

    Returns
    -------
    bootstrap.Administrator | Failure
        The node's public CA and observed UID, or a selection refusal.
        For example, two concatenated UIDs cannot identify a namespace.
    """
    digest = await inspect_ca(request, origin, target, inherited)
    if isinstance(digest, Failure):
        return digest
    return await _admin(request, origin, digest)


async def _admin(
    request: Creation, origin: bootstrap.Origin, digest: str
) -> bootstrap.Administrator:
    """Read the namespace through the attributed node's kubeadm client.

    Returns
    -------
    bootstrap.Administrator
        The observed namespace UID paired with the checked node CA.

    Raises
    ------
    bootstrap.TargetMismatchError
        For example, kubectl returned an empty UID.
    """
    container = origin.created_container
    try:
        uid = await _read(origin.backend.uid, request.platform, request, container)
    except node_transport.RefusalError as error:
        msg = "Cannot establish node-admin marker"
        raise bootstrap.TargetMismatchError(msg) from error
    except OSError, ValueError:
        pass
    else:
        bootstrap.require_marker_uid(uid)
        return bootstrap.Administrator(container, bootstrap.Marker(digest, uid))
    msg = "Cannot establish node-admin marker"
    raise bootstrap.TargetMismatchError(msg)
