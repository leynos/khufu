"""Freeze the kind candidate shipped inside this build before the platform lock.

Admission and worker revalidation call freeze with observed versions and a
platform. Creation validates the fixed topology and records canonical public
inputs so plan comparison detects changes across processes. The caller must
establish where readings came from. See the 2.1.2 ExecPlan for provenance.
"""

import dataclasses as dc
import hashlib
import json
import re
import typing as typ

if typ.TYPE_CHECKING:
    import collections.abc as cabc

# The public bytes come from bf4d5c3, tests/fixtures/baseline/episodic/preview.toml.
_CANDIDATE = (
    b'{"helm":"4.1.1","kind":"0.32.0","kubectl":"1.36.2",'
    b'"node":"docker.io/kindest/node:v1.36.1@sha256:'
    b'3489c7674813ba5d8b1a9977baea8a6e553784dab7b84759d1014dbd78f7ebd5",'
    b'"platform":"linux/amd64","podman":"5.8.2"}'
)
_DIGEST = "c277f5c9e1b5f23fc27284a1e347538f9e8f9d026fb4800ce4c81647802367c7"
_TOOLS = ("kind", "podman", "kubectl", "helm")


def _canonical(value: object) -> str:
    """Encode fixed public JSON without reordering arrays.

    Returns
    -------
    str
        Compact ASCII text.
    """
    return json.dumps(value, separators=(",", ":"), sort_keys=True)


# kind v0.32.0 defaults, with host DNS search inheritance explicitly disabled.
_NETWORK = _canonical({
    "apiServerAddress": "127.0.0.1",
    "apiServerPort": 0,
    "ipFamily": "ipv4",
    "podSubnet": "10.244.0.0/16",
    "serviceSubnet": "10.96.0.0/16",
    "disableDefaultCNI": False,
    "kubeProxyMode": "iptables",
    "dnsSearch": [],
})
_BASELINE = _canonical({
    "kind": "Cluster",
    "apiVersion": "kind.x-k8s.io/v1alpha4",
    "nodes": [{"role": "control-plane"}],
    "networking": json.loads(_NETWORK),
})


class InvalidEnvironmentError(ValueError):
    """The environment identifier cannot safely name a kind node."""


@dc.dataclass(frozen=True, slots=True)
class Creation:
    """Public creation evidence, independent of subsequently observed state.

    Examples
    --------
    Persist the resolved request's `configuration` beside its `fingerprint`.
    """

    environment_id: str
    platform_digest: str
    node: str
    configuration: str

    def __post_init__(self) -> None:
        """Protect the command even when reconstructing a persisted request.

        Raises
        ------
        ValueError
            On divergence from the packaged candidate.
        InvalidEnvironmentError
            For a malformed name.
        """
        # Reserve fourteen characters for the "-control-plane" suffix.
        name = self.environment_id
        if not isinstance(name, str) or not re.fullmatch(
            r"[a-z0-9](?:[a-z0-9-]{0,47}[a-z0-9])?", name
        ):
            msg = "Invalid environment identifier"
            raise InvalidEnvironmentError(msg)
        if (self.platform_digest, self.node) != (_DIGEST, _pins()["node"]):
            msg = "Unexpected candidate platform"
            raise ValueError(msg)
        if self.configuration != _BASELINE:
            msg = "Unexpected kind configuration"
            raise ValueError(msg)

    @property
    def encoding(self) -> bytes:
        """Encode stable platform inputs.

        Returns
        -------
        bytes
            Versioned fingerprint preimage.
        """
        return _canonical({
            "version": 1,
            "platform": self.platform_digest,
            "node": self.node,
            "configuration": json.loads(self.configuration),
        }).encode("ascii")

    @property
    def fingerprint(self) -> str:
        """Hash effective platform inputs.

        Returns
        -------
        str
            SHA-256 in hexadecimal.
        """
        return hashlib.sha256(self.encoding).hexdigest()


def _pins() -> dict[str, str]:
    """Verify packaged bytes before decoding any field.

    Returns
    -------
    dict[str,str]
        Fixed candidate pins.

    Raises
    ------
    ValueError
        On incomplete or modified inputs.
    """
    if hashlib.sha256(_CANDIDATE).hexdigest() != _DIGEST:
        msg = "Candidate digest mismatch"
        raise ValueError(msg)
    return json.loads(_CANDIDATE)


def freeze(
    environment_id: str,
    readings: cabc.Mapping[str, object],
    platform: str,
    config: cabc.Mapping[str, object] | None = None,
) -> Creation:
    """Resolve the witnessed single-node topology with explicit loopback.

    Returns
    -------
    Creation
        Validated public inputs for submission and worker revalidation.

    Raises
    ------
    ValueError
        For unsupported host evidence or cluster inputs.

    Examples
    --------
    Use `freeze("preview", readings, "linux/amd64", config)` before enqueueing.
    """
    pins = _pins()
    if platform != pins["platform"] or any(
        readings.get(tool.upper() + "_VERSION") != pins[tool] for tool in _TOOLS
    ):
        msg = "Unsupported candidate platform"
        raise ValueError(msg)
    resolved = _BASELINE if config is None else _resolve(config)
    return Creation(environment_id, _DIGEST, pins["node"], resolved)


def _resolve(config: cabc.Mapping[str, object]) -> str:
    """Resolve omitted settings before comparing ordered nodes and public inputs.

    Returns
    -------
    str
        Canonical effective configuration for validation by Creation.

    Raises
    ------
    ValueError
        If the input contains an unsupported network or topology.
    """
    network = config.get("networking", {})
    if isinstance(network, dict):
        effective = {**config, "networking": {**json.loads(_NETWORK), **network}}
        # Creation also checks scalar bytes because Python equates False with 0.
        if effective == json.loads(_BASELINE):
            return _canonical(effective)
    msg = "Invalid kind configuration"
    raise ValueError(msg)


MAX_NAME_BYTES = 49
MAX_CREATION_BYTES = 16_384


def _bounded(value: bytes, limit: int) -> bool:
    """Check the stored type and byte cap before decoding.

    Returns
    -------
    bool
        For example, an empty body always fails.
    """
    return type(value) is bytes and 1 <= len(value) <= limit


def restore(name: bytes, body: bytes) -> Creation:
    """Recover public inputs without treating replay as a fresh host check.

    Returns
    -------
    Creation
        For example, restore(b"preview", frozen.encoding) retains the name.

    Raises
    ------
    ValueError
        If the stored body is malformed or the candidate has changed.
    InvalidEnvironmentError
        For a malformed name.
    """
    if not _bounded(name, MAX_NAME_BYTES) or not name.isascii():
        msg = "Invalid environment identifier"
        raise InvalidEnvironmentError(msg)
    if not _bounded(body, MAX_CREATION_BYTES):
        msg = "Invalid creation body"
        raise ValueError(msg)
    # The single supported topology lets us compare without parsing stored JSON.
    creation = Creation(name.decode("ascii"), _DIGEST, _pins()["node"], _BASELINE)
    if body != creation.encoding:
        msg = "Unexpected creation body"
        raise ValueError(msg)
    return creation
