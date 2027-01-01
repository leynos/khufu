"""Guard CPython 3.14 installs of Cyclopts, cuprum, femtologging and espressoTUI.

Check the Python range, femtologging source-build guard and hashed registry
wheels for direct pins in the root pyproject.toml and uv.lock. These checks
are independent of the interpreter running pytest. They complement the cold
installation in .github/workflows/ci.yml.
"""

import re
import string
import tempfile
import tomllib
from pathlib import Path

import pytest
import tomli_w
from hypothesis import example, given, settings
from hypothesis import strategies as st

ROOT = Path(__file__).resolve().parents[1]
RUNTIME = ("cyclopts", "cuprum", "femtologging", "espressotui")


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
    assert package.get("wheels"), f"No wheels for {distribution}"
    for wheel in package["wheels"]:
        assert wheel["url"].endswith(".whl"), "Non-wheel entry"
        algorithm, separator, digest = wheel["hash"].partition(":")
        assert algorithm + separator == "sha256:", "Wrong digest algorithm"
        assert len(digest) == 64, "Invalid SHA-256 length"
        assert all(char in string.hexdigits for char in digest), (
            "Invalid SHA-256 characters"
        )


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
    ],
)
def test_reject_policy_drift(tmp_path: Path, old: str, new: str, reason: str) -> None:
    """Verify each manifest fault reaches its own policy diagnostic."""
    source = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    (tmp_path / "pyproject.toml").write_text(
        source.replace(old, new, 1), encoding="utf-8"
    )
    (tmp_path / "uv.lock").write_bytes((ROOT / "uv.lock").read_bytes())
    with pytest.raises(AssertionError, match=reason):
        _check_policy(tmp_path, "cuprum")


@pytest.mark.parametrize(
    ("fault", "reason"),
    [
        ("source", "Wrong registry"),
        ("missing", "No wheels for cuprum"),
        ("empty", "No wheels for cuprum"),
        ("archive", "Non-wheel entry"),
        ("algorithm", "Wrong digest algorithm"),
        ("length", "Invalid SHA-256 length"),
    ],
)
def test_reject_lock_drift(tmp_path: Path, fault: str, reason: str) -> None:
    """Change one resolved package without depending on lockfile formatting."""
    (tmp_path / "pyproject.toml").write_bytes((ROOT / "pyproject.toml").read_bytes())
    lock = tomllib.loads((ROOT / "uv.lock").read_text(encoding="utf-8"))
    (package,) = (item for item in lock["package"] if item["name"] == "cuprum")
    wheel = package["wheels"][0]
    match fault:
        case "source":
            package["source"] = {"directory": "local"}
        case "missing":
            del package["wheels"]
        case "empty":
            package["wheels"] = []
        case "archive":
            wheel["url"] = wheel["url"].removesuffix(".whl") + ".zip"
        case "algorithm":
            wheel["hash"] = wheel["hash"].replace("sha256:", "md5:", 1)
        case "length":
            wheel["hash"] = wheel["hash"][:-2]
    (tmp_path / "uv.lock").write_text(tomli_w.dumps(lock), encoding="utf-8")
    with pytest.raises(AssertionError, match=reason):
        _check_policy(tmp_path, "cuprum")


@given(
    digest=st.one_of(
        st.text(),
        st.text().map("sha256:".__add__),
        st.text(string.hexdigits, min_size=63, max_size=65).map("sha256:".__add__),
    )
)
@example(digest="sha256:" + "g" * 64)
@example(digest="sha256:" + "00 " * 32)
@example(digest="sha256:" + "aB" * 32)
@example(digest="sha256::")
@settings(deadline=None)
def test_digest_contract(digest: str) -> None:
    """Only a complete hexadecimal SHA-256 should pass the lock policy."""
    lock = tomllib.loads((ROOT / "uv.lock").read_text(encoding="utf-8"))
    (package,) = (item for item in lock["package"] if item["name"] == "cuprum")
    package["wheels"][0]["hash"] = digest
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        (root / "pyproject.toml").write_bytes((ROOT / "pyproject.toml").read_bytes())
        (root / "uv.lock").write_text(
            tomli_w.dumps({"package": [package]}), encoding="utf-8"
        )
        if re.fullmatch(r"sha256:[0-9A-Fa-f]{64}", digest):
            _check_policy(root, "cuprum")
            return
        if not digest.startswith("sha256:"):
            reason = "Wrong digest algorithm"
        elif len(digest) != 71:
            reason = "Invalid SHA-256 length"
        else:
            reason = "Invalid SHA-256 characters"
        with pytest.raises(AssertionError, match=reason):
            _check_policy(root, "cuprum")
