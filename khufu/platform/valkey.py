"""Render only the pinned Hyperspike single-primary client contract."""

import typing as typ

from khufu.platform import fixtures

if typ.TYPE_CHECKING:
    from khufu.platform.lock import PlatformLock


def _check_topology(spec: dict[str, typ.Any], topology: str) -> None:
    """Reject clustered clients and shape drift, including Boolean counts.

    Raises
    ------
    ValueError
        For unsupported semantics, for example a second primary.
    """
    counts = spec.get("nodes"), spec.get("replicas")
    supported = (
        topology == "single-primary",
        all(type(count) is int for count in counts),
        counts == (1, 0),
    )
    if not all(supported):
        msg = "UNSUPPORTED_SERVICE_TOPOLOGY"
        raise ValueError(msg)


def _check_auth(spec: dict[str, typ.Any]) -> None:
    """Require the password reference without importing a production Secret.

    Raises
    ------
    ValueError
        If anonymous access or a different trust model would be needed.
    """
    password = spec.get("servicePassword")
    accepted = (
        spec.get("anonymousAuth") is False,
        spec.get("tls") is False,
        password == {"name": "valkey-password", "key": "password"},
    )
    if not all(accepted):
        msg = "INVALID_VALKEY_AUTH"
        raise ValueError(msg)


def render_valkey(
    lock: PlatformLock, source: bytes, target: fixtures.Target, topology: str
) -> bytes:
    """Project a locked Valkey, for example corbusier-valkey in local.

    Returns
    -------
    bytes
        Canonical resource bytes referencing a local application Secret.
    """
    template = fixtures.fixture(lock, source, "valkey", "hyperspike.io/v1/Valkey")
    spec = template["spec"]
    _check_topology(spec, topology)
    _check_auth(spec)
    name = f"{target.application}-valkey"
    local: dict[str, object] = {
        "nodes": spec["nodes"],
        "replicas": spec["replicas"],
        "resources": spec["resources"],
        "storage": {"resources": spec["storage"]["resources"]},
        "anonymousAuth": False,
        "servicePassword": {"name": f"{name}-auth", "key": "password"},
        "tls": False,
    }
    return fixtures.encode_resource(template, target, name, local)
