"""Check source identity changes against every pinned lock entry.

Mutations start with the actual synthetic TOML bytes to exercise validation
and canonicalization together, including nested operator and schema records.
"""

import re
from collections import Counter

import pytest
from hypothesis import given
from hypothesis import strategies as st

from khufu.platform.lock import PlatformLock
from tests.test_platform_lock import SOURCE

_PINS = re.findall(rb'(?:revision|sha256) = "([0-9a-f]+)"', SOURCE)


@pytest.mark.parametrize("pin", _PINS)
def test_each_pin(pin: bytes) -> None:
    """Mutate a valid pin and independently reject truncation at that position."""
    assert SOURCE.count(pin) == 1, "Ambiguous mutation"
    replacement = (b"a" if pin[:1] != b"a" else b"b") + pin[1:]
    original = PlatformLock(SOURCE)
    altered = PlatformLock(SOURCE.replace(pin, replacement))
    assert altered.digest != original.digest, "Pin excluded from lock"
    config = {"kind": "Cluster"}
    assert altered.fingerprint(config) != original.fingerprint(config), (
        "Platform lock excluded from fingerprint"
    )
    with pytest.raises(ValueError, match=r"^INVALID_PLATFORM_LOCK$"):
        PlatformLock(SOURCE.replace(pin, pin[:-1]))
    with pytest.raises(ValueError, match=r"^INVALID_PLATFORM_LOCK$"):
        PlatformLock(SOURCE.replace(pin, b"0" * len(pin)))


@given(st.sampled_from(_PINS), st.text(max_size=32))
def test_malformed_pin(pin: bytes, replacement: str) -> None:
    """A short text value cannot be an immutable source identity."""
    with pytest.raises(ValueError, match=r"^INVALID_PLATFORM_LOCK$"):
        PlatformLock(SOURCE.replace(pin, replacement.encode()))


@pytest.mark.parametrize(
    "index", [i for i, line in enumerate(SOURCE.splitlines()) if b" = " in line]
)
def test_required_key(index: int) -> None:
    """No scalar can disappear from the effective model."""
    lines = SOURCE.splitlines()
    del lines[index]
    with pytest.raises(ValueError, match=r"^INVALID_PLATFORM_LOCK$"):
        PlatformLock(b"\n".join(lines))


_ALTERNATIVES = {
    "repository": "https://example.invalid/synthetic/alternate",
    "version": "2.3.4",
    "image": "example.invalid/replacement/image",
    "kube_version": ">=1.2.0",
    "evidence": "147668c1-cdf6-4779-baea-83f9429ad175",
}


def _field_cases() -> dict[str, bytes]:
    """Name each non-digest mutation by its table and scalar key.

    Returns
    -------
    dict[str, bytes]
        One independent candidate for each mutable non-digest field.
    """
    lines = SOURCE.splitlines()
    section = "root"
    cases = {}
    for index, line in enumerate(lines):
        if line.startswith(b"["):
            section = line.decode().strip("[]")
        key = line.partition(b"=")[0].strip().decode()
        if key in _ALTERNATIVES:
            updated = lines.copy()
            updated[index] = f'{key} = "{_ALTERNATIVES[key]}"'.encode()
            cases[f"{section}.{key}"] = b"\n".join(updated)
    return cases


_FIELDS = _field_cases()


def test_inventory_coverage() -> None:
    """Require the full mutation set even if fixture formatting changes."""
    expected = {
        "repository": 19,
        "version": 16,
        "image": 6,
        "kube_version": 6,
        "evidence": 1,
    }
    counts = Counter(name.rsplit(".", 1)[1] for name in _FIELDS)
    assert counts == expected, "Incomplete field controls"


@pytest.mark.parametrize("field", _FIELDS)
def test_valid_field_mutation(field: str) -> None:
    """Bind the inventory and effective identity to each valid scalar change."""
    original = PlatformLock(SOURCE)
    changed = PlatformLock(_FIELDS[field])
    assert changed.digest != original.digest, f"Lock omitted {field}"
    config = {"kind": "Cluster"}
    assert changed.fingerprint(config) != original.fingerprint(config), (
        f"Fingerprint omitted {field}"
    )
    if field == "images.node.image":
        assert (
            changed.node == _ALTERNATIVES["image"] + "@" + original.node.split("@")[1]
        ), "Node reference did not follow its repository"
    else:
        assert changed.node == original.node, "Unrelated field changed the node"
