"""Require every package resource and check byte identity before decoding."""

import hashlib
import json
import tomllib
import typing as typ

import pytest

from khufu.platform import resources
from khufu.platform.lock import PlatformLock
from tests.test_platform_lock import SOURCE

if typ.TYPE_CHECKING:
    from pathlib import Path

FIELDS = tomllib.loads(SOURCE.decode())
FIXTURES = FIELDS["fixtures"]
ASSETS = {
    "shared-fixtures.json": (FIXTURES["sha256"], {"$id": FIXTURES["bundle_id"]}),
    "shared-fixtures.schema.json": (
        FIXTURES["schema_sha256"],
        {"$id": FIXTURES["schema_id"]},
    ),
    "cnpg.schema.json": (
        FIELDS["schemas"]["postgresql.cnpg.io/v1/Cluster"]["sha256"],
        {"type": "object"},
    ),
    "valkey.schema.json": (
        FIELDS["schemas"]["hyperspike.io/v1/Valkey"]["sha256"],
        {"type": "object"},
    ),
}


def _package(root: Path, override: bytes | None = None) -> PlatformLock:
    """Populate only synthetic package data.

    Returns
    -------
    PlatformLock
        Exact synthetic candidate, for example with an invalid bundle.
    """
    raw = SOURCE
    for name, (digest, document) in ASSETS.items():
        data = json.dumps(document).encode()
        if override is not None and name == "shared-fixtures.json":
            data = override
        (root / name).write_bytes(data)
        raw = raw.replace(digest.encode(), hashlib.sha256(data).hexdigest().encode())
    return PlatformLock(raw)


@pytest.mark.parametrize("name", ASSETS)
def test_required(name: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Tamper before decoding, then remove the same resource entirely."""
    monkeypatch.setattr(resources, "files", lambda _: tmp_path)
    lock = _package(tmp_path)
    assets = resources.read_assets(lock)
    assert assets[name] == (tmp_path / name).read_bytes(), "changed asset bytes"
    (tmp_path / name).write_bytes(b"{")
    with pytest.raises(ValueError, match="PLATFORM_ASSET_DIGEST"):
        resources.read_assets(lock)
    (tmp_path / name).unlink()
    with pytest.raises(ValueError, match="PLATFORM_ASSET_UNAVAILABLE"):
        resources.read_assets(lock)


@pytest.mark.parametrize("invalid", [b"{", b"[]", b"{}", b'{"$id":"wrong"}'])
def test_invalid(
    invalid: bytes, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Matching hashes cannot excuse malformed content."""
    monkeypatch.setattr(resources, "files", lambda _: tmp_path)
    lock = _package(tmp_path, invalid)
    with pytest.raises(ValueError, match="INVALID_PLATFORM_ASSET"):
        resources.read_assets(lock)


@pytest.mark.parametrize("extra", ['"$id":"wrong"', '"unexpected":NaN'])
def test_ambiguous_json(
    extra: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A later correct identifier must not hide a duplicate or non-JSON scalar."""
    monkeypatch.setattr(resources, "files", lambda _: tmp_path)
    identifier = json.dumps(FIXTURES["bundle_id"])
    data = f'{{{extra},"$id":{identifier}}}'.encode()
    lock = _package(tmp_path, data)
    with pytest.raises(ValueError, match="INVALID_PLATFORM_ASSET"):
        resources.read_assets(lock)
