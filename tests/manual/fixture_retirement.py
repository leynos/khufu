"""Rehearse the nine-file retirement in a disposable export of the Git index.

Run explicitly with pytest from a fully staged worktree. Only the export loses
the test fixture. This rehearsal cannot authorize the live CNPG migration.
"""

import sys
import tempfile
import zipfile
from pathlib import Path

import cuprum
import pytest

from tests.test_package_boundaries import ROOT, _builder, _require_success

MODULES = {
    "tests/test_episodic_postgres_fixture.py",
    "tests/test_episodic_postgres_readiness.py",
    "tests/test_episodic_startup.py",
}
FILES = MODULES | {
    "tests/episodic_bootstrap.py",
    "tests/episodic_postgres.py",
    "tests/episodic_postgres_source.py",
    "tests/episodic_startup.py",
    "tests/features/episodic_postgres_extraction.feature",
    "tests/fixtures/episodic/bootstrap.toml",
}
PUBLIC = "tests/test_public_fixture_exclusion.py"


def _wheel(source: Path, output: Path) -> dict[str, bytes]:
    """Build and read the complete payload independently of ZIP timestamps.

    Returns
    -------
    dict[str, bytes]
        Contents keyed by member name, including distribution metadata.
    """
    _require_success(
        _builder("uv")("build", "--wheel", "--out-dir", str(output)), source
    )
    (wheel,) = output.glob("*.whl")
    with zipfile.ZipFile(wheel) as archive:
        members = archive.namelist()
        if len(set(members)) != len(members):
            pytest.fail("Duplicate wheel member")
        if not any(name.endswith("/entry_points.txt") for name in members):
            pytest.fail("Missing wheel entry points")
        return {name: archive.read(name) for name in members}


def _pytest(*args: str) -> cuprum.SafeCmd:
    """Keep the original checkout off the child interpreter's import path.

    Returns
    -------
    cuprum.SafeCmd
        For example, an isolated collection command.
    """
    # An editable install exposes the original tree via a .pth file even
    # with -I. Load dependencies without executing site startup hooks.
    script = """
import sys
import sysconfig
sys.path.extend({sysconfig.get_path("purelib"), sysconfig.get_path("platlib")})
import pytest
raise SystemExit(pytest.main(sys.argv[1:]))
"""
    return _builder(sys.executable)(
        "-I", "-B", "-S", "-c", script, "-q", "-p", "no:cacheprovider", *args
    )


def _collect(source: Path) -> list[str]:
    """Collect test identifiers including all parameter variants.

    Returns
    -------
    list[str]
        Sorted node IDs, retaining any duplicates.
    """
    command = _pytest("--collect-only", "--snapshot-warn-unused", "tests")
    result = command.run_sync(context=cuprum.ExecutionContext(cwd=source))
    if result.exit_code != 0:
        pytest.fail("Cannot collect the exported suite")
    lines = (result.stdout or "").splitlines()
    nodes = sorted(line for line in lines if line.startswith("tests/") and "::" in line)
    if not any(line.startswith(f"{len(nodes)} tests collected") for line in lines):
        pytest.fail("Incomplete collection output")
    return nodes


def _survivors(nodes: list[str]) -> list[str]:
    """Require the fixture and public refusal tests before subtracting nodes.

    Returns
    -------
    list[str]
        All collected cases except the three fixture-only modules.
    """
    modules = {node.partition("::")[0] for node in nodes}
    if not (MODULES | {PUBLIC}) <= modules:
        pytest.fail("Incomplete initial collection")
    return [node for node in nodes if node.partition("::")[0] not in MODULES]


def _seed_dependency(source: Path) -> None:
    """Prove that a surviving import cannot resolve the checkout's helper."""
    probe = "tests/test_retirement_probe.py"
    with (source / probe).open("x", encoding="utf-8") as stream:
        stream.write("import tests.episodic_postgres\n")
    result = _pytest("--collect-only", probe).run_sync(
        context=cuprum.ExecutionContext(cwd=source)
    )
    expected = "No module named 'tests.episodic_postgres'"
    if result.exit_code != pytest.ExitCode.INTERRUPTED or expected not in (
        result.stdout or ""
    ):
        pytest.fail("Seeded import did not expose the missing fixture")


@pytest.mark.timeout(180)
def test_retirement() -> None:
    """Compare two wheel builds and collections in one private index export."""
    build = ROOT / "build"
    build.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=build) as directory:
        root = Path(directory)
        source = root / "source"
        export = _builder("git")("checkout-index", "--all", f"--prefix={source}/")
        _require_success(export, ROOT)
        original = _collect(source)
        expected = _survivors(original)
        before = _wheel(source, root / "original")
        for path in FILES:
            (source / path).unlink()
        if _collect(source) != expected:
            pytest.fail("Retained test collection changed")
        _require_success(_pytest(PUBLIC), source)
        if _wheel(source, root / "retired") != before:
            pytest.fail("Retirement changed the distribution")
        _seed_dependency(source)
