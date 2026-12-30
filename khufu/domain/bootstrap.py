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
class InspectedImage:
    """Image facts before provenance is known, including a reported digest."""

    config: str
    digest: str
    platform: str
    repositories: tuple[str, ...]


def _require_config(
    request: Creation, expected: str, actual: str, repositories: tuple[str, ...]
) -> None:
    """Require the exact config and a matching pin regardless of alias order."""
    _require(condition=_digest(expected) and actual == expected)
    _require(
        condition=isinstance(repositories, tuple)
        and request.repository_pin in repositories
    )


def require_image(
    request: Creation, config: str, digest: str, image: InspectedImage
) -> None:
    """Check independent node and image observations before provenance checks.

    For example, a matching reported digest cannot excuse a different platform.
    """
    _require_config(request, config, image.config, image.repositories)
    _require(condition=digest.startswith("sha256:") and _digest(digest[7:]))
    _require(condition=image.digest == digest and image.platform == request.platform)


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


def _check_backend(connection: Backend) -> None:
    """Require a bound local user, connection and storage identity."""
    _require(condition=connection.local_rootless is True)
    _require(condition=type(connection.uid) is int and connection.uid > 0)
    _require(condition=_digest(connection.storage) and _digest(connection.connection))


def require_origin(origin: Origin) -> None:
    """Check prior absence and full identifiers before addressing a node.

    For example, Podman accepts shortened IDs but this boundary cannot.
    """
    _check_backend(origin.backend)
    _require(condition=origin.absent is True and _digest(origin.created_container))


def _check_image(request: Creation, node: Observation) -> None:
    """Require the pinned repository digest on the specific image used."""
    image = node.image
    _require_config(request, node.image_id, image.image_id, image.repositories)
    _require(condition=isinstance(image.manifest, str))
    _require(
        condition=image.manifest.startswith("sha256:") and _digest(image.manifest[7:])
    )


def _check_marker(request: Creation, node: Observation) -> None:
    """Match the loopback route, independent CA and both authenticated UIDs."""
    client = node.client
    _require(condition=type(node.port) is int and 1 <= node.port <= _MAX_PORT)
    _require(condition=client.context == f"kind-{request.environment_id}")
    _require(condition=client.endpoint == f"https://127.0.0.1:{node.port}")
    _require(condition=node.admin.container == node.container)
    _require(condition=_digest(node.node_ca) and client.marker.ca == node.node_ca)
    require_markers(node.admin, client)


def _identity(
    request: Creation, expected: Backend, container: str, node: Observation
) -> Identity:
    """Check each observation independently.

    Returns
    -------
    Identity
        Stable fields only, excluding repository order and unrelated pins.
    """
    _check_backend(expected)
    _check_backend(node.backend)
    _require(condition=node.backend == expected)
    _require(condition=_digest(container) and node.container == container)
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
    require_origin(before)
    initial = _identity(request, before.backend, before.created_container, first)
    if initial != _identity(request, before.backend, before.created_container, final):
        msg = "Cluster identity changed before readiness"
        raise TargetMismatchError(msg)
    return initial


def recheck(recorded: Identity, node: Observation) -> None:
    """Compare a fresh observation with a previously authenticated identity.

    For example, recheck(recorded, node) rejects a replacement namespace
    even when both independent reads agree on its new UID.

    Raises
    ------
    TargetMismatchError
        If any authenticated identity field differs.
    """
    observed = _identity(recorded.request, recorded.backend, recorded.container, node)
    if observed != recorded:
        msg = "Cluster identity differs from readiness"
        raise TargetMismatchError(msg)


def require_marker_uid(uid: str) -> None:
    """Check the exact namespace UID shape used by both readers.

    Raises
    ------
    TargetMismatchError
        For example, trailing whitespace invalidates the observation.
    """
    if not isinstance(uid, str) or not re.fullmatch(
        r"[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}", uid
    ):
        msg = "Invalid namespace marker"
        raise TargetMismatchError(msg)


def require_markers(admin: Administrator, client: Client) -> None:
    """Require one canonical namespace UID and CA across independent reads.

    For example, a recreated namespace invalidates the prior observation.
    """
    _require(condition=admin.marker == client.marker)
    require_marker_uid(client.marker.uid)
