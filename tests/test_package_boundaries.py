"""Verify the boundary gate in a clean tree and the package in an isolated install."""

import shutil
import sys
import tempfile
import zipfile
from pathlib import Path

import cuprum

from tests.test_import_boundaries import LAYERS

ROOT = Path(__file__).resolve().parents[1]


def _builder(executable: str) -> cuprum.SafeCmdBuilder:
    """Restrict the test catalogue to one selected interpreter or installer.

    Returns
    -------
    cuprum.SafeCmdBuilder
        A builder for the selected test program.
    """
    program = cuprum.Program(executable)
    project = cuprum.ProjectSettings(
        name="package-tests",
        programs=(program,),
        documentation_locations=(),
        noise_rules=(),
    )
    return cuprum.sh.make(
        program, catalogue=cuprum.ProgramCatalogue(projects=(project,))
    )


def _require_success(command: cuprum.SafeCmd, cwd: Path) -> None:
    """Require a successful real child process."""
    result = command.run_sync(context=cuprum.ExecutionContext(cwd=cwd))
    assert result.exit_code == 0, result.stderr or result.stdout


def test_seeded_lint_boundary(tmp_path: Path) -> None:
    """The lint suites fail on a seeded module and recover after its removal."""
    tests = tmp_path / "tests"
    tests.mkdir()
    (tests / "__init__.py").touch()
    for module in (
        "import_boundaries",
        "substrate_fitness",
        "substrate_scopes",
        "test_import_boundaries",
        "test_import_boundaries_bdd",
    ):
        shutil.copyfile(ROOT / "tests" / f"{module}.py", tests / f"{module}.py")
    feature = Path("features/import_boundaries.feature")
    (tests / feature).parent.mkdir()
    shutil.copyfile(ROOT / "tests" / feature, tests / feature)
    for layer in LAYERS:
        package = tmp_path / "khufu" / layer
        package.mkdir(parents=True)
        (package / "__init__.py").touch()
    probe = tmp_path / "khufu/domain/boundary_probe.py"
    probe.write_text("\n\nimport logging as log\n", encoding="utf-8")
    command = _builder(sys.executable)(
        "-m",
        "pytest",
        "-q",
        "tests/test_import_boundaries.py",
        "tests/test_import_boundaries_bdd.py",
    )
    failed = command.run_sync(context=cuprum.ExecutionContext(cwd=tmp_path))
    assert failed.exit_code == 1, "Expected a failing assertion"
    expected = "khufu/domain/boundary_probe.py:3: domain imports logging"
    assert expected in (failed.stdout or ""), "Lint missed the seeded module"
    probe.unlink()
    _require_success(command, tmp_path)


def test_installed_boundaries() -> None:
    """A wheel must expose every layer to an interpreter without espresso."""
    build = ROOT / "build"
    build.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=build) as directory:
        root = Path(directory)
        uv = _builder("uv")
        _require_success(uv("build", "--wheel", "--out-dir", directory), ROOT)
        (wheel,) = root.glob("*.whl")
        with zipfile.ZipFile(wheel) as archive:
            expected = {f"khufu/{layer}/__init__.py" for layer in LAYERS}
            assert expected <= set(archive.namelist()), "Missing layer in wheel"
            for member in archive.namelist():
                assert not member.startswith("tests/"), "Packaged test tree"
                assert "episodic_postgres" not in member, "Packaged extraction fixture"
                if member.endswith("/entry_points.txt"):
                    assert b"episodic_postgres" not in archive.read(member), (
                        "Public extraction entry point"
                    )
        python = root / ".venv/bin/python"
        _require_success(
            _builder(sys.executable)("-m", "venv", "--without-pip", ".venv"), root
        )
        _require_success(
            uv("pip", "install", "--no-deps", "--python", str(python), str(wheel)), root
        )
        script = """
import importlib.util
import sys
assert importlib.util.find_spec("espresso") is None
assert importlib.util.find_spec("tests") is None
for layer in sys.argv[1:]:
    importlib.import_module("khufu." + layer)
assert "espresso" not in sys.modules
"""
        _require_success(_builder(str(python))("-I", "-c", script, *LAYERS), root)
