"""Guard CPython 3.14 installs of Cyclopts, cuprum, femtologging and espressoTUI.

Check the Python range, femtologging source-build guard and hashed registry
wheels for direct pins in the root pyproject.toml and uv.lock. These checks
are independent of the interpreter running pytest. They complement the cold
installation in .github/workflows/ci.yml.
"""

import tomllib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
RUNTIME = ("cyclopts", "cuprum", "femtologging", "espressotui", "pyyaml")


def _check_policy(root: Path, distribution: str) -> None:
    """Check one distribution and its interpreter and installer constraints."""
    manifest = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))
    project = manifest["project"]
    assert project["requires-python"] == ">=3.14,<3.15", (
        "Keep the qualified Python range"
    )
    guards = manifest["tool"]["uv"].get("no-build-package", [])
    assert "femtologging" in guards, "Reject local Rust builds"
    lock = tomllib.loads((root / "uv.lock").read_text(encoding="utf-8"))
    pins = {requirement.lower() for requirement in project["dependencies"]}
    (package,) = (item for item in lock["package"] if item["name"] == distribution)
    assert f"{distribution}=={package['version']}" in pins, "Missing direct pin"
    assert package["source"] == {"registry": "https://pypi.org/simple"}, (
        "Wrong registry"
    )
    assert package["wheels"], f"No wheels for {distribution}"
    for wheel in package["wheels"]:
        assert wheel["url"].endswith(".whl"), "Non-wheel entry"
        algorithm, digest = wheel["hash"].split(":")
        assert algorithm == "sha256", "Wrong digest algorithm"
        assert len(bytes.fromhex(digest)) == 32, "Invalid SHA-256 length"


@pytest.mark.parametrize("distribution", RUNTIME)
def test_runtime_pin_has_locked_wheel(distribution: str) -> None:
    """Match the direct pin to a hashed registry wheel in the resolved lock."""
    _check_policy(ROOT, distribution)


@pytest.mark.parametrize(
    ("old", "new", "reason"),
    [
        ("cuprum==", "cuprum==9", "Missing direct pin"),
        ('no-build-package = ["femtologging"]', "", "Reject local Rust builds"),
        (">=3.14,<3.15", ">=3.14", "Keep the qualified Python range"),
        (".whl", ".zip", "Non-wheel entry"),
    ],
)
def test_reject_policy_drift(tmp_path: Path, old: str, new: str, reason: str) -> None:
    """Verify each fault reaches its own policy diagnostic in an isolated copy."""
    for name in ("pyproject.toml", "uv.lock"):
        source = (ROOT / name).read_text(encoding="utf-8")
        if name == "pyproject.toml" and old != ".whl":
            source = source.replace(old, new, 1)
        if name == "uv.lock" and old == ".whl":
            prefix, marker, tail = source.partition('name = "cuprum"')
            source = prefix + marker + tail.replace(old, new, 1)
        (tmp_path / name).write_text(source, encoding="utf-8")
    with pytest.raises(AssertionError, match=reason):
        _check_policy(tmp_path, "cuprum")
