"""Read only public Podman node facts for a supervised creation.

These projections cannot establish the platform manifest or authorize use.
"""

import asyncio
import dataclasses as dc
import json
import re
import typing as typ

import cuprum

from khufu.adapters import client_document, private_kubeconfig, trust_anchor
from khufu.adapters.commands import _namespace_args, _podman
from khufu.adapters.commands.creation import current_worker
from khufu.adapters.commands.creation_host import check_worker
from khufu.adapters.commands.creation_window import ByteSink
from khufu.adapters.commands.worker_tools import identities
from khufu.domain import bootstrap
from khufu.domain.environment import Creation
from khufu.schemas.envelope import Failure

if typ.TYPE_CHECKING:
    import collections.abc as cabc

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
_ID = r"[0-9a-f]{64}"
_NODE = re.compile(rf"({_ID}) ({_ID}) (sha256:{_ID})\n")
_REPOSITORY = re.compile(
    rf"[a-z0-9.-]+(?::[0-9]+)?(?:/[a-z0-9]+(?:[._-]+[a-z0-9]+)*)+@sha256:{_ID}"
)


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
    """Read one bounded projection in the verified local worker.

    Returns
    -------
    str
        Empty on inconsistent host or process evidence.
    """
    if not _worker_matches(uid, platform):
        return ""
    command = _podman("--remote=false", *_arguments(kind, identifier))
    return await _capture(command)


def _worker_matches(uid: int, platform: str) -> bool:
    """Revalidate the worker and its tools before every query.

    Returns
    -------
    bool
        False on a changed user or platform.
    """
    worker = current_worker()
    check_worker(worker)
    if uid != worker.account.uid or platform != worker.platform:
        return False
    identities(uid, worker.search_path)
    return True


async def _capture(command: cuprum.SafeCmd) -> str:
    """Capture a bounded public command result.

    Returns
    -------
    str
        Empty on stderr, overflow or unsuccessful exit.
    """
    out, err = ByteSink(_LIMIT), ByteSink(_LIMIT)
    context = cuprum.ExecutionContext(
        stdout_sink=out, stderr_sink=err, encoding="latin-1", cancel_grace=0
    )
    async with asyncio.timeout(5):
        result = await command.run(context=context, capture=False, echo=True)
    if any((result.exit_code, err.tell(), out.tell() > _LIMIT)):
        return ""
    return out.getvalue()


def _single_record(line: str, prefix: str) -> bool:
    """Check identity before decoding projected JSON.

    Returns
    -------
    bool
        False for an extra record, even if its identity also matches.
    """
    return line.startswith(prefix) and re.fullmatch(r"[ -~]+\n", line) is not None


def _matches(facts: NodeFacts, line: str) -> bool:
    """Compare the exact config and independent repository membership.

    Returns
    -------
    bool
        True only for a single coherent projection.
    """
    prefix = f"{facts.config_id} {facts.reported_digest} {facts.platform} "
    if not _single_record(line, prefix):
        return False
    pins = json.loads(line[len(prefix) : -1])
    return (
        isinstance(pins, list)
        and all(isinstance(pin, str) and _REPOSITORY.fullmatch(pin) for pin in pins)
        and len(set(pins)) == len(pins)
        and facts.repository_pin in pins
    )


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
        match = _NODE.fullmatch(first)
        if match and match[1] == container:
            facts = NodeFacts(
                container, match[2], match[3], platform, request.repository_pin
            )
            second = await _read(uid, platform, "image", facts.config_id)
            if _matches(facts, second):
                return facts
    except OSError, ValueError, RecursionError:
        pass
    msg = "Cannot establish node identity"
    raise bootstrap.TargetMismatchError(msg)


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

    For example, a changed config invalidates even a matching port.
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
    """Compare fresh node facts with a previously selected private endpoint.

    Returns
    -------
    NodeFacts
        Only the exact node whose running route matched.

    Raises
    ------
    bootstrap.TargetMismatchError
        For example, a stopped node cannot support further reads.
    """
    facts = await inspect_node(request, origin)
    try:
        line = await _read(
            origin.backend.uid, facts.platform, "route", facts.container_id
        )
        if _route(facts, line) == endpoint:
            return facts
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
    """Bind the selected endpoint and anchor to the attributed node.

    Returns
    -------
    str
        The agreed public fingerprint.

    Raises
    ------
    bootstrap.TargetMismatchError
        On absent or inconsistent evidence.
    """
    facts = await _verified_route(request, origin, selected.endpoint)
    try:
        observed = await _read(
            origin.backend.uid, facts.platform, "ca", facts.container_id
        )
        if trust_anchor.fingerprint(observed.encode("latin-1")) == selected.fingerprint:
            return selected.fingerprint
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
    """Read the fresh node's namespace.

    Returns
    -------
    bootstrap.Administrator
        The public observation.

    Raises
    ------
    bootstrap.TargetMismatchError
        On absent evidence.
    """
    container = origin.created_container
    try:
        uid = await _read(origin.backend.uid, request.platform, request, container)
    except OSError, ValueError:
        pass
    else:
        bootstrap.require_marker_uid(uid)
        return bootstrap.Administrator(container, bootstrap.Marker(digest, uid))
    msg = "Cannot establish node-admin marker"
    raise bootstrap.TargetMismatchError(msg)
