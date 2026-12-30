"""Bind Nile Valley #213 to an unqualified test-only lock."""

import hashlib
from pathlib import Path

from khufu.platform.lock import PlatformLock

ROOT = Path(__file__).parent / "fixtures/platform"
BUNDLE = (ROOT / "shared-fixtures.json").read_bytes()
DIGEST = "9f9838fcb5d4e722a463179e6e587ce7b3919065985eb509574163176341d25b"


def candidate(source: bytes = BUNDLE) -> PlatformLock:
    """Bind the fixture bytes without claiming real image or CRD qualification.

    Returns
    -------
    PlatformLock
        A synthetic lock, for example with an intentionally malformed fixture.
    """
    raw = (ROOT / "unqualified.toml").read_text(encoding="utf-8")
    for operator, version in (("cnpg", "0.26.1"), ("valkey", "0.0.60")):
        before, key, after = raw.partition(f"[charts.{operator}]")
        raw = (
            before
            + key
            + after.replace('version = "1.2.3"', f'version = "{version}"', 1)
        )
    raw = raw.replace(
        "5b4818f81c7256e686ba2e0537258c852c6f5c3e646e84f9625f8744ede6a8f8",
        hashlib.sha256(source).hexdigest(),
    )
    return PlatformLock(raw.encode())
