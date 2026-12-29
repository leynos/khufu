"""Check the pinned Episodic image inputs and pricing cards by hand.

Run the manual gate in docs/execplans/roadmap-1.2.1.md with SOURCE, LEGACY
and MIGRATION pointing to the pinned Episodic trees. The record in
tests/fixtures/baseline/episodic/preview.toml supplies the expected digests
and card names. Unlike tests/test_episodic_baseline.py, this test imports
episodic.cost.pricing_catalogue from SOURCE to exercise the boot catalogue.
"""

import hashlib
import importlib
import os
import tomllib
from pathlib import Path

import pytest

RECORD = Path("tests/fixtures/baseline/episodic/preview.toml")


def test_preview_inputs(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify image inputs and exercise the real catalogue used at application boot."""
    source, legacy, migration = (
        Path(os.environ[name]).resolve(strict=True)
        for name in ("SOURCE", "LEGACY", "MIGRATION")
    )
    record = tomllib.loads(RECORD.read_text(encoding="utf-8"))
    build = record["build"]
    _check_digests(source, migration)
    monkeypatch.syspath_prepend(str(source))
    catalogue = importlib.import_module("episodic.cost.pricing_catalogue")
    if not catalogue.__file__ or not Path(catalogue.__file__).resolve().is_relative_to(
        source
    ):
        pytest.fail("Wrong pricing catalogue import")
    current = source / build["pricing"]
    cards = build["pricing_schemas"]
    expected_count = 3
    if len(cards) != expected_count or set(cards) != {
        path.name for path in current.glob("*.yaml")
    }:
        pytest.fail("Unexpected pricing card inventory")
    catalogue.FilePricingCatalogue(current)
    for name in cards:
        target = tmp_path / name
        target.write_bytes((legacy / build["pricing"] / name).read_bytes())
        with pytest.raises(
            catalogue.PricingCatalogueError,
            match=r"legacy document fields.*pricing_snapshot_id",
        ):
            catalogue.FilePricingCatalogue(tmp_path)
        target.unlink()


def _check_digests(source: Path, migration: Path) -> None:
    """Compare the archived inputs with the deployment record."""
    record = tomllib.loads(RECORD.read_text(encoding="utf-8"))
    build, deployment = record["build"], record["deployment"]
    inputs = {
        source / "Dockerfile": build["dockerfile"],
        source / "pyproject.toml": build["project"],
        source / "uv.lock": build["lock"],
        source / "charts/episodic/values.local.yaml": deployment["values"],
        migration / deployment["migration"]: deployment["migration_sha256"],
    }
    for path, digest in inputs.items():
        if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
            pytest.fail(f"Changed input {path.name}")
