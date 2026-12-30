"""Decode the closed version-one TOML platform inventory without I/O.

The schema enumerates every mandatory source. A valid inventory identifies
candidate bytes, but does not establish their provenance or compatibility.
Only the packaged resource boundary can admit a lock for use.
"""

import dataclasses as dc
import hashlib
import json
import re
import tomllib
import typing as typ

from khufu.domain.environment import platform_encoding

type _Shape = dict[str, _Shape | re.Pattern[str]]

_DIGEST = re.compile(r"(?!0{64})[0-9a-f]{64}")
_VERSION = re.compile(r"(?:0|[1-9][0-9]*)(?:\.(?:0|[1-9][0-9]*)){2}")
_HOST = r"(?:[a-z0-9](?:[a-z0-9-]*[a-z0-9])?\.)+[a-z]{2,}"
_SOURCE: _Shape = {
    "repository": re.compile(
        r"https://" + _HOST + r"(?:/[A-Za-z0-9][A-Za-z0-9_.-]*){2}"
    ),
    "revision": re.compile(r"(?!0{40})[0-9a-f]{40}"),
    "sha256": _DIGEST,
}
_RELEASE: _Shape = {**_SOURCE, "version": _VERSION}
_IMAGE: _Shape = {
    **_RELEASE,
    "image": re.compile(_HOST + r"(?:/[a-z0-9]+(?:[._-][a-z0-9]+)*)+"),
}
_CHART: _Shape = {
    **_RELEASE,
    # Preserve the source constraint verbatim. Helm interpretation belongs
    # to compatibility preflight. Empty explicitly represents an absent field.
    "kube_version": re.compile(r"(?:[!-~][ -~]*)?"),
}
_FIXTURES: _Shape = {
    **_SOURCE,
    "schema_sha256": _DIGEST,
    "bundle_id": re.compile(r"urn:nile-valley:fixture-specifications:1\.0\.0"),
    "schema_id": re.compile(r"urn:nile-valley:fixture-specifications:schema:1\.0\.0"),
}
_LAYOUT: _Shape = {
    "format": re.compile(r"1"),
    "platform": re.compile(r"linux/amd64"),
    "evidence": re.compile(r"[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}"),
    "tools": dict.fromkeys(("kind", "podman", "kubectl", "helm"), _RELEASE),
    "images": dict.fromkeys(
        (
            "node",
            "storage",
            "postgresql",
            "valkey",
            "cnpg_controller",
            "valkey_controller",
        ),
        _IMAGE,
    ),
    "charts": dict.fromkeys(
        ("episodic", "ghillie", "corbusier", "wildside", "cnpg", "valkey"), _CHART
    ),
    "schemas": {
        "postgresql.cnpg.io/v1/Cluster": _SOURCE,
        "hyperspike.io/v1/Valkey": _SOURCE,
    },
    "fixtures": _FIXTURES,
}


def _matches(value: object, rule: _Shape | re.Pattern[str]) -> bool:
    """Require every declared key once and match the complete scalar string.

    Returns
    -------
    bool
        False for either added or missing fields, including nested tables.
    """
    if isinstance(rule, re.Pattern):
        return isinstance(value, str) and rule.fullmatch(value) is not None
    if not isinstance(value, dict) or value.keys() != rule.keys():
        return False
    return all(
        isinstance(key, str) and _matches(item, rule[key])
        for key, item in value.items()
    )


def _decode_lock(source: bytes) -> dict[str, typ.Any]:
    """Parse TOML without disclosing invalid values in the public refusal.

    Returns
    -------
    dict[str, typ.Any]
        A complete inventory with validated scalar leaves.

    Raises
    ------
    ValueError
        For malformed UTF-8, invalid TOML or any layout violation.
    """
    msg = "INVALID_PLATFORM_LOCK"
    if not isinstance(source, bytes) or not source:
        raise ValueError(msg)
    try:
        document = tomllib.loads(source.decode("utf-8"))
    except ValueError, RecursionError:
        # Keep parser details out of the public exception and its context.
        document = {}
    layout: _Shape = _LAYOUT
    if "traefik" in document:
        layout = {**_LAYOUT, "traefik": {"chart": _CHART, "image": _IMAGE}}
    if not _matches(document, layout):
        raise ValueError(msg)
    return document


@dc.dataclass(frozen=True, slots=True, init=False)
class PlatformLock:
    """Hold only immutable, validated data for a candidate lock.

    For example, compare PlatformLock(source).digest with a receipt's lock
    digest. Construction alone never qualifies an installation.
    """

    encoding: bytes = dc.field(repr=False)
    digest: str
    node: str
    evidence: str

    def __init__(self, source: bytes) -> None:
        """Freeze the complete model and derive the node reference from its pin."""
        document = _decode_lock(source)
        encoding = json.dumps(document, sort_keys=True, separators=(",", ":")).encode()
        node = document["images"]["node"]
        reference = f"{node['image']}@sha256:{node['sha256']}"
        object.__setattr__(self, "encoding", encoding)
        object.__setattr__(self, "digest", hashlib.sha256(encoding).hexdigest())
        object.__setattr__(self, "node", reference)
        object.__setattr__(self, "evidence", document["evidence"])

    def fingerprint(self, configuration: object) -> str:
        """Bind the effective cluster settings to this inventory and node.

        For example, use the resolved networking settings before comparing
        environments. This does not authenticate a cluster.

        Returns
        -------
        str
            Lowercase SHA-256 of the versioned platform preimage.
        """
        preimage = platform_encoding(self.digest, self.node, configuration)
        return hashlib.sha256(preimage).hexdigest()
