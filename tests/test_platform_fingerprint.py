"""Verify the independently computed preimage shared with environment creation.

Only the platform inputs and effective cluster configuration affect reuse.
Formatting and key order cannot change either identity.
"""

import hashlib
import json

import pytest
from hypothesis import given
from hypothesis import strategies as st

from khufu.platform.lock import PlatformLock
from tests.test_platform_lock import SOURCE

_CONFIG = {"kind": "Cluster", "nodes": [{"role": "control-plane"}]}


def test_preimage() -> None:
    """Check all four versioned fields independently of the domain helper."""
    lock = PlatformLock(SOURCE)
    document = {
        "version": 1,
        "platform": lock.digest,
        "node": lock.node,
        "configuration": _CONFIG,
    }
    expected = json.dumps(document, sort_keys=True, separators=(",", ":")).encode()
    assert lock.fingerprint(_CONFIG) == hashlib.sha256(expected).hexdigest(), (
        "Effective platform identity changed"
    )


@given(st.permutations(SOURCE.split(b"\n\n")[1:]), st.sampled_from([b" ", b"\t", b""]))
def test_order(sections: list[bytes], space: bytes) -> None:
    """Reorder tables and vary comments and whitespace around assignment."""
    header = SOURCE.split(b"\n\n")[0]
    reordered = b"\n\n".join([header, *sections]).replace(b" = ", space + b"=" + space)
    lock = PlatformLock(SOURCE)
    other = PlatformLock(b"# another comment\n" + reordered)
    assert lock.digest == other.digest, "Formatting changed lock identity"
    assert lock.fingerprint(_CONFIG) == other.fingerprint(
        dict(reversed(_CONFIG.items()))
    ), "Key order changed effective identity"


@given(st.integers(min_value=0, max_value=65534))
def test_network_identity(port: int) -> None:
    """Every change in an effective network parameter affects the identity."""
    lock = PlatformLock(SOURCE)
    original = lock.fingerprint({**_CONFIG, "networking": {"apiServerPort": port}})
    updated = lock.fingerprint({**_CONFIG, "networking": {"apiServerPort": port + 1}})
    assert original != updated, "Network input omitted"


@pytest.mark.parametrize("bad", [{1: "cluster"}, {"invalid": float("inf")}, {}, []])
def test_configuration_refusal(bad: object) -> None:
    """Never collapse non-string keys, missing data or non-JSON values."""
    with pytest.raises(ValueError, match=r"^Invalid platform configuration$"):
        PlatformLock(SOURCE).fingerprint(bad)


@pytest.mark.parametrize(
    ("field", "original", "changed"),
    [
        ("apiServerAddress", "127.0.0.1", "127.0.0.2"),
        ("podSubnet", "10.244.0.0/16", "10.245.0.0/16"),
        ("serviceSubnet", "10.96.0.0/16", "10.97.0.0/16"),
        ("ipFamily", "ipv4", "dual"),
        ("disableDefaultCNI", False, True),
        ("kubeProxyMode", "iptables", "ipvs"),
    ],
    ids=str,
)
def test_effective_network(field: str, original: object, changed: object) -> None:
    """Distinguish typed networking settings independently of the API port."""
    lock = PlatformLock(SOURCE)
    before = {**_CONFIG, "networking": {field: original}}
    after = {**_CONFIG, "networking": {field: changed}}
    assert lock.fingerprint(before) != lock.fingerprint(after), f"Omitted {field}"


def test_node_sequence() -> None:
    """Preserve list multiplicity, ordering and per-node settings."""
    lock = PlatformLock(SOURCE)
    control = {"role": "control-plane"}
    worker = {"role": "worker"}
    variants = [
        [control],
        [control, worker],
        [control, worker, worker],
        [worker, control],
        [control, {**worker, "labels": {"pool": "preview"}}],
    ]
    fingerprints = {lock.fingerprint({**_CONFIG, "nodes": nodes}) for nodes in variants}
    assert len(fingerprints) == len(variants), "Node topology collapsed"
