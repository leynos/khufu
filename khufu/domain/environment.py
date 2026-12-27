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
# kind v0.32.0 defaults, with host DNS search inheritance explicitly disabled.
_NETWORK = {
    "apiServerAddress": "127.0.0.1",
    "apiServerPort": 0,
    "ipFamily": "ipv4",
    "podSubnet": "10.244.0.0/16",
    "serviceSubnet": "10.96.0.0/16",
    "disableDefaultCNI": False,
    "kubeProxyMode": "iptables",
    "dnsSearch": [],
}
_BASELINE = {
    "kind": "Cluster",
    "apiVersion": "kind.x-k8s.io/v1alpha4",
    "nodes": [{"role": "control-plane"}],
    "networking": _NETWORK,
}


def _canonical(value: object) -> str:
    """Encode fixed public JSON without reordering arrays.

    Returns
    -------
    str
        Compact ASCII text.
    """
    return json.dumps(value, separators=(",", ":"), sort_keys=True, allow_nan=False)


def platform_encoding(platform_digest: str, node: str, configuration: object) -> bytes:
    """Encode the effective public cluster mapping for both platform sources.

    For example, changing the control-plane topology changes the preimage.
    Callers resolve defaults and enforce topology policy before fingerprinting.

    Returns
    -------
    bytes
        Canonical ASCII JSON, preserving the existing version-one encoding.

    Raises
    ------
    ValueError
        If configuration is empty or cannot round-trip as a JSON object.
    """
    if isinstance(configuration, dict) and configuration:
        try:
            document = _canonical({
                "version": 1,
                "platform": platform_digest,
                "node": node,
                "configuration": configuration,
            })
            if json.loads(document)["configuration"] == configuration:
                return document.encode("ascii")
        except TypeError, ValueError, RecursionError:
            pass
    msg = "Invalid platform configuration"
    raise ValueError(msg)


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
        if self.configuration != _canonical(_BASELINE):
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
        return platform_encoding(
            self.platform_digest, self.node, json.loads(self.configuration)
        )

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
    config: cabc.Mapping[str, object] = _BASELINE,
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
    if not _supported(config):
        msg = "Invalid kind configuration"
        raise ValueError(msg)
    return Creation(environment_id, _DIGEST, pins["node"], _canonical(_BASELINE))


def _supported(config: cabc.Mapping[str, object]) -> bool:
    """Resolve omitted settings before comparing ordered nodes and public inputs.

    Returns
    -------
    bool
        True only for a semantically identical cluster with exact scalar types.
    """
    network = config.get("networking", {})
    if not isinstance(network, dict):
        return False
    effective = {**config, "networking": {**_NETWORK, **network}}
    # Python equates False with 0. Check the scalar representation as well.
    return effective == _BASELINE and _canonical(effective) == _canonical(_BASELINE)
