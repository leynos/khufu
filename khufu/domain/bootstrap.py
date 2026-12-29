"""Match public observations of a fresh cluster without acquiring credentials.

Only adapters that independently authenticated both reads may produce Marker
observations. This policy checks their agreement before the readiness transaction.
"""

import dataclasses as dc
import re
import typing as typ

if typ.TYPE_CHECKING:
    from khufu.domain.environment import Creation


_MAX_PORT = 65535
_FULL_DIGEST = re.compile(r"[0-9a-f]{64}")


class TargetMismatchError(ValueError):
    """The observed target does not establish ownership."""


@dc.dataclass(frozen=True, slots=True)
class Backend:
    """Local engine owner and fingerprints of storage and connection."""

    uid: int
    storage: str
    connection: str
    local_rootless: bool


@dc.dataclass(frozen=True, slots=True)
class Origin:
    """Prior absence and the full node ID attributed to this creation intent."""

    backend: Backend
    absent: bool
    created_container: str


@dc.dataclass(frozen=True, slots=True)
class Image:
    """One inspected config ID, platform manifest and unordered repository pins."""

    image_id: str
    manifest: str
    repositories: tuple[str, ...]


@dc.dataclass(frozen=True, slots=True)
class Marker:
    """Public CA fingerprint and authenticated kube-system namespace UID."""

    ca: str
    uid: str


@dc.dataclass(frozen=True, slots=True)
class Client:
    """Marker read through the verified private kubeconfig and explicit context."""

    context: str
    endpoint: str
    marker: Marker


@dc.dataclass(frozen=True, slots=True)
class Administrator:
    """Independent node-admin reading addressed by full container ID."""

    container: str
    marker: Marker


@dc.dataclass(frozen=True, slots=True)
class Observation:
    """One complete node inspection and two authenticated namespace reads."""

    backend: Backend
    container: str
    image_id: str
    image: Image
    port: int
    node_ca: str
    client: Client
    admin: Administrator


@dc.dataclass(frozen=True, slots=True)
class Identity:
    """Stable fields from matching observations, excluding unrelated tags."""

    request: Creation
    backend: Backend
    container: str
    image_id: str
    manifest: str
    marker: Marker
    endpoint: str


def _require(*, condition: bool) -> None:
    """Fail closed without copying identifiers into diagnostics.

    Raises
    ------
    TargetMismatchError
        For missing or contradictory evidence.
    """
    if not condition:
        msg = "Cluster creation observations disagree"
        raise TargetMismatchError(msg)


def _digest(value: str) -> bool:
    """Accept only full lower-case SHA-256 text.

    Returns
    -------
    bool
        Whether a digest or full container identifier is well formed.
    """
    return isinstance(value, str) and _FULL_DIGEST.fullmatch(value) is not None


def _check_origin(origin: Origin) -> None:
    """Reject ambiguous provenance before comparing post-creation evidence."""
    engine = origin.backend
    _require(condition=origin.absent is True and _digest(origin.created_container))
    _require(condition=engine.local_rootless is True)
    _require(condition=type(engine.uid) is int and engine.uid > 0)
    _require(condition=_digest(engine.storage) and _digest(engine.connection))


def _check_image(request: Creation, node: Observation) -> None:
    """Require the pinned repository digest on the specific image used."""
    image = node.image
    _require(condition=_digest(node.image_id) and image.image_id == node.image_id)
    _require(condition=isinstance(image.manifest, str))
    _require(
        condition=image.manifest.startswith("sha256:") and _digest(image.manifest[7:])
    )
    tagged, _, digest = request.node.partition("@")
    repository = tagged.rsplit(":", 1)[0]
    _require(
        condition=isinstance(image.repositories, tuple)
        and f"{repository}@{digest}" in image.repositories
    )


def _check_marker(request: Creation, node: Observation) -> None:
    """Match the loopback route, independent CA and both authenticated UIDs."""
    client = node.client
    _require(condition=type(node.port) is int and 1 <= node.port <= _MAX_PORT)
    _require(condition=client.context == f"kind-{request.environment_id}")
    _require(condition=client.endpoint == f"https://127.0.0.1:{node.port}")
    _require(condition=node.admin.container == node.container)
    _require(condition=_digest(node.node_ca) and client.marker.ca == node.node_ca)
    _require(condition=node.admin.marker == client.marker)
    uid = client.marker.uid
    _require(
        condition=isinstance(uid, str)
        and re.fullmatch(r"[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}", uid)
        is not None
    )


def _identity(request: Creation, origin: Origin, node: Observation) -> Identity:
    """Check each observation independently.

    Returns
    -------
    Identity
        Stable fields only, excluding repository order and unrelated pins.
    """
    _require(condition=node.backend.local_rootless is True)
    _require(condition=type(node.backend.uid) is int and node.backend == origin.backend)
    _require(condition=node.container == origin.created_container)
    _check_image(request, node)
    _check_marker(request, node)
    return Identity(
        request,
        node.backend,
        node.container,
        node.image_id,
        node.image.manifest,
        node.client.marker,
        node.client.endpoint,
    )


def confirm_agreement(
    request: Creation, before: Origin, first: Observation, final: Observation
) -> Identity:
    """Compare supplied observations for stable, consistent creation evidence.

    The caller must supply observations that the adapters authenticated.
    The caller owns the subsequent readiness transaction.

    Returns
    -------
    Identity
        For example, adding an unrelated repository tag leaves identity stable.

    Raises
    ------
    TargetMismatchError
        If either read contradicts provenance, platform or its independent peer.
    """
    _check_origin(before)
    initial = _identity(request, before, first)
    if initial != _identity(request, before, final):
        msg = "Cluster identity changed before readiness"
        raise TargetMismatchError(msg)
    return initial
