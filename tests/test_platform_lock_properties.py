"""Check source identity changes against every pinned lock entry.

Mutations start with the actual synthetic TOML bytes to exercise validation
and canonicalization together, including nested operator and schema records.
"""

import re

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
