"""Exercise the platform lock with synthetic, deliberately unqualified inputs.

The fixture is a closed parser example. It cannot authorize installation or
demonstrate source provenance, operator compatibility or host qualification.
"""

import dataclasses as dc
import hashlib
import json
import tomllib
import typing as typ
from pathlib import Path

import pytest

from khufu.platform import resources
from khufu.platform.lock import PlatformLock

SAMPLE = Path(__file__).parent / "fixtures/platform/unqualified.toml"
SOURCE = SAMPLE.read_bytes()


def test_identity() -> None:
    """Compare every canonical byte with an independently decoded fixture."""
    fields = tomllib.loads(SOURCE.decode())
    expected = json.dumps(fields, sort_keys=True, separators=(",", ":")).encode()
    lock = PlatformLock(SOURCE)
    assert lock.encoding == expected, "Canonical model omitted or altered fields"
    assert lock.digest == hashlib.sha256(expected).hexdigest(), "Wrong lock digest"
    assert lock.evidence == fields["evidence"], "Lost receipt identity"
    node = fields["images"]["node"]
    assert lock.node == f"{node['image']}@sha256:{node['sha256']}", "Unpinned node"


@pytest.mark.parametrize("field", ["encoding", "digest", "node", "evidence"])
def test_immutable(field: str) -> None:
    """Prevent replacement of either the canonical bytes or derived inputs."""
    lock = PlatformLock(SOURCE)
    with pytest.raises(dc.FrozenInstanceError):
        setattr(lock, field, b"")


@pytest.mark.parametrize(
    ("before", "after"),
    [
        (b'format = "1"', b'format = "2"'),
        (b'format = "1"', b"format = 1"),
        (b'format = "1"', b'format = "1"\nformat = "1"'),
        (b'format = "1"', b'extra = "secret-canary"'),
        (b"linux/amd64", b"windows/amd64"),
        (b"1457981a", b"../../private"),
        (b"tools.helm", b"tools.missing"),
        (b"images.storage", b"images.extra"),
        (b"1.2.3", b"latest"),
        (b"1.2.3", b"1.2"),
        (b"https://example.invalid", b"../repo"),
        (b"synthetic/tools-kind", b"synthetic/tools-kind/tree/main"),
        (b'kube_version = ">=1.0.0"', b'kube_version = "  "'),
        (b"https://example.invalid", b"https://user:canary@example.invalid"),
        (b"registry.invalid/unit/node", b"registry.invalid/unit/node:latest"),
        (b"charts.ghillie", b"charts.extra"),
        (b"kube_version", b"range"),
        (b"postgresql.cnpg.io/v1/Cluster", b"postgresql.cnpg.io/v2/Cluster"),
        (b"hyperspike.io/v1/Valkey", b"postgresql.cnpg.io/v1/Cluster"),
        (b"schema_sha256", b"other_sha256"),
        (b":schema:1.0.0", b":schema:2.0.0"),
        (b"bundle_id", b"application_override"),
        (b"[fixtures]", b"[fixtures]\nunexpected = 0.1"),
        (b"[fixtures]", b"[fixtures]\nunknown = 2026-01-01"),
    ],
)
def test_refuse_mutation(before: bytes, after: bytes) -> None:
    """Reject schema drift and unpinned sources without reflecting input."""
    altered = SOURCE.replace(before, after, 1)
    assert altered != SOURCE, "Control did not change fixture"
    with pytest.raises(ValueError, match=r"^INVALID_PLATFORM_LOCK$"):
        PlatformLock(altered)


@pytest.mark.parametrize("data", [b"", b"\xff", b"[[", b"\x00", "raw", None])
def test_bad_stream(data: object) -> None:
    """Invalid byte streams and non-byte inputs have the same fixed refusal."""
    with pytest.raises(ValueError, match=r"^INVALID_PLATFORM_LOCK$"):
        PlatformLock(typ.cast("bytes", data))


@pytest.mark.parametrize(
    ("data", "code"),
    [
        (SOURCE, "UNQUALIFIED_PLATFORM_LOCK"),
        (b"[", "INVALID_PLATFORM_LOCK"),
        (None, "PLATFORM_LOCK_UNAVAILABLE"),
    ],
    ids=["unqualified", "invalid", "absent"],
)
def test_packaged_refusal(
    data: bytes | None, code: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The same resource boundary rejects invalid and unqualified package data."""
    if data is not None:
        (tmp_path / "platform.lock.toml").write_bytes(data)
        monkeypatch.setattr(resources, "files", lambda _: tmp_path)
    with pytest.raises(ValueError, match=f"^{code}$"):
        resources.load_lock()
