"""Own the release-only platform lock boundary.

Ordinary use cannot supply a path or replace the packaged resource. The
current build has no qualification verifier, so even valid data fails closed.
"""

import hashlib
import json
import typing as typ
from importlib.resources import files

from khufu.platform.lock import PlatformLock


def load_lock() -> typ.Never:
    """Check the packaged lock before admission, without external discovery.

    For example, a wheel with no lock raises PLATFORM_LOCK_UNAVAILABLE.
    PlatformLock propagates INVALID_PLATFORM_LOCK for malformed data.

    Raises
    ------
    ValueError
        If the package data is unavailable or lacks verified evidence.
    """
    try:
        source = files("khufu.platform").joinpath("platform.lock.toml").read_bytes()
    except OSError:
        msg = "PLATFORM_LOCK_UNAVAILABLE"
        raise ValueError(msg) from None
    PlatformLock(source)
    msg = "UNQUALIFIED_PLATFORM_LOCK"
    raise ValueError(msg)


def _unique(items: list[tuple[str, object]]) -> dict[str, object]:
    """Reject duplicate fields, including nested schema definitions.

    Returns
    -------
    dict[str, object]
        A JSON object with unambiguous keys.

    Raises
    ------
    ValueError
        If a key has two meanings.
    """
    result = dict(items)
    if len(result) != len(items):
        msg = "DUPLICATE_ASSET_FIELD"
        raise ValueError(msg)
    return result


def _invalid_constant(_value: str) -> typ.Never:
    """Reject non-standard JSON constants, for example NaN.

    Raises
    ------
    ValueError
        For every such token.
    """
    msg = "INVALID_ASSET_CONSTANT"
    raise ValueError(msg)


def _document(data: bytes, identity: str | None) -> None:
    """Check the minimum document shape after successful byte verification.

    Raises
    ------
    ValueError
        For malformed objects or a mismatched fixture identifier.
    """
    msg = "INVALID_PLATFORM_ASSET"
    try:
        body = json.loads(
            data.decode(), object_pairs_hook=_unique, parse_constant=_invalid_constant
        )
    except ValueError, RecursionError:
        raise ValueError(msg) from None
    if not all((isinstance(body, dict), body)):
        raise ValueError(msg)
    if identity is not None and body.get("$id") != identity:
        raise ValueError(msg)


def read_assets(lock: PlatformLock) -> dict[str, bytes]:
    """Read candidate bytes exclusively from fixed wheel resource paths.

    For example, an absent Valkey schema prevents returning the entire set.
    Matching bytes do not establish provenance or CRD conformance.

    Returns
    -------
    dict[str, bytes]
        Independently verified fixture, sidecar and two CRD schema payloads.

    Raises
    ------
    ValueError
        For any missing, altered or malformed input.
    """
    fields = json.loads(lock.encoding)
    fixtures = fields["fixtures"]
    schemas = fields["schemas"]
    expected = {
        "shared-fixtures.json": (fixtures["sha256"], fixtures["bundle_id"]),
        "shared-fixtures.schema.json": (
            fixtures["schema_sha256"],
            fixtures["schema_id"],
        ),
        "cnpg.schema.json": (schemas["postgresql.cnpg.io/v1/Cluster"]["sha256"], None),
        "valkey.schema.json": (schemas["hyperspike.io/v1/Valkey"]["sha256"], None),
    }
    package = files("khufu.platform")
    result = {}
    for name, (digest, identity) in expected.items():
        try:
            data = package.joinpath(name).read_bytes()
        except OSError:
            msg = "PLATFORM_ASSET_UNAVAILABLE"
            raise ValueError(msg) from None
        if hashlib.sha256(data).hexdigest() != digest:
            msg = "PLATFORM_ASSET_DIGEST"
            raise ValueError(msg)
        _document(data, identity)
        result[name] = data
    return result
