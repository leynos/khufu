"""Protect the runtime installation policy independently of the CI interpreter."""

import tomllib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
RUNTIME = {"cyclopts", "cuprum", "femtologging", "espressotui"}


def test_python_series_matches_qualified_wheels() -> None:
    """Prevent newer interpreters from selecting a source-only distribution."""
    manifest = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    assert manifest["project"]["requires-python"] == ">=3.14,<3.15", (
        "Keep the qualified Python range"
    )


def test_femtologging_cannot_fall_back_to_rust() -> None:
    """Require the project guard even when CI supplies a stricter command flag."""
    manifest = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    assert "femtologging" in manifest["tool"]["uv"].get("no-build-package", []), (
        "Reject local Rust builds"
    )


@pytest.mark.parametrize("distribution", sorted(RUNTIME))
def test_runtime_pin_has_locked_wheel(distribution: str) -> None:
    """Match the direct pin to a hashed registry wheel in the resolved lock."""
    manifest = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    lock = tomllib.loads((ROOT / "uv.lock").read_text(encoding="utf-8"))
    pins = {requirement.lower() for requirement in manifest["project"]["dependencies"]}
    (package,) = (item for item in lock["package"] if item["name"] == distribution)
    assert f"{distribution}=={package['version']}" in pins, (
        f"Missing direct pin for {distribution}"
    )
    assert package["source"] == {"registry": "https://pypi.org/simple"}, (
        f"Unexpected registry for {distribution}"
    )
    assert package["wheels"], f"No wheels for {distribution}"
    for wheel in package["wheels"]:
        assert wheel["url"].endswith(".whl"), f"Non-wheel entry for {distribution}"
        algorithm, digest = wheel["hash"].split(":")
        assert algorithm == "sha256", f"Wrong digest algorithm for {distribution}"
        assert len(bytes.fromhex(digest)) == 32, (
            f"Invalid SHA-256 length for {distribution}"
        )
