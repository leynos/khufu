"""Exercise the platform lock from a runtime-only isolated interpreter.

Run with Python -I in a disposable installation. A test-only resource is
introduced after verifying the pristine release does not provide a lock.
"""

import hashlib
import sys
from importlib.resources import files
from pathlib import Path

from khufu.platform import resources
from khufu.platform.lock import PlatformLock


def _require(message: str, *, condition: bool) -> None:
    """Keep installed checks active regardless of interpreter optimization.

    Raises
    ------
    RuntimeError
        If an installed resource violates its contract.
    """
    if not condition:
        raise RuntimeError(message)


def _unavailable() -> None:
    """Fail if ordinary loading ever selects the synthetic document."""
    try:
        resources.load_lock()
    except ValueError as exc:
        _require(
            "Unexpected refusal", condition=str(exc) == "PLATFORM_LOCK_UNAVAILABLE"
        )
        return
    _require("Accepted an unqualified resource", condition=False)


def verify(digest: str) -> None:
    """Check wheel origin and exact test-only bytes, then corrupt those bytes."""
    package = Path(resources.__file__).resolve().parent
    _require("Loaded source checkout", condition=package.is_relative_to(sys.prefix))
    _require(
        "Unexpected production lock",
        condition=not (package / "platform.lock.toml").exists(),
    )
    _unavailable()
    target = package / "unqualified.toml"
    _require("Test vector shipped to users", condition=not target.exists())
    target.write_bytes(Path("unqualified.toml").read_bytes())
    data = files("khufu.platform").joinpath(target.name).read_bytes()
    _require(
        "Changed resource bytes", condition=hashlib.sha256(data).hexdigest() == digest
    )
    lock = PlatformLock(data)
    try:
        resources.read_assets(lock)
    except ValueError as exc:
        _require(
            "Wrong missing asset classification",
            condition=str(exc) == "PLATFORM_ASSET_UNAVAILABLE",
        )
    else:
        _require("Unexpected packaged candidate resources", condition=False)
    _require("Lock digest used raw TOML", condition=lock.digest != digest)
    _require(
        "Missing configuration",
        condition=lock.fingerprint({"kind": "Cluster"}) != lock.digest,
    )
    _unavailable()
    target.write_bytes(data + b'\nextra = "forbidden"\n')
    try:
        PlatformLock(target.read_bytes())
    except ValueError as exc:
        _require(
            "Wrong corrupt input classification",
            condition=str(exc) == "INVALID_PLATFORM_LOCK",
        )
        return
    _require("Accepted an altered test resource", condition=False)


if __name__ == "__main__":
    verify(sys.argv[1])
