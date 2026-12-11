"""Tests for the substrate fitness rules."""

import tomllib
from pathlib import Path

import pytest

from tests.substrate_fitness import entry_point_violations, source_violations

ROOT = Path(__file__).resolve().parents[1]


def test_the_package_introduces_no_plugin_surface() -> None:
    """Every module under ``khufu/`` is free of the forbidden surface."""
    modules = sorted((ROOT / "khufu").rglob("*.py"))
    assert len(modules) >= 2, "the repository scan must see the package"
    found = {
        module.relative_to(ROOT): source_violations(module.read_text(encoding="utf-8"))
        for module in modules
    }
    violations = {path: codes for path, codes in found.items() if codes}
    assert not violations, f"provider surface introduced: {violations}"


def test_the_package_metadata_introduces_no_entry_point_group() -> None:
    """The real ``pyproject.toml`` declares no ``[project.entry-points]``."""
    pyproject = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    assert not entry_point_violations(pyproject), "pyproject.toml declares a group"
    assert pyproject["project"]["name"] == "khufu-cli", "distribution must be khufu-cli"


@pytest.mark.parametrize(
    ("text", "code"),
    [
        ("from importlib.metadata import entry_points as ep\n", "entry-points-api"),
        (
            "import importlib.metadata\n\nimportlib.metadata.entry_points()\n",
            "entry-points-api",
        ),
        (
            "from importlib import metadata as md\n\nmd.entry_points()\n",
            "entry-points-api",
        ),
        (
            (
                "import importlib as il\nimport importlib.metadata\n\n"
                "il.metadata.entry_points()\n"
            ),
            "entry-points-api",
        ),
        (
            (
                "def load():\n    import importlib.metadata as md\n\n"
                "    return md.entry_points()\n"
            ),
            "entry-points-api",
        ),
        (
            (
                "def load():\n    for _ in range(1):\n"
                "        import importlib.metadata as md\n"
                "    return md.entry_points()\n"
            ),
            "entry-points-api",
        ),
        (
            (
                "def load():\n    with manager():\n"
                "        import importlib.metadata as md\n"
                "    return md.entry_points()\n"
            ),
            "entry-points-api",
        ),
        (
            (
                "def load():\n    try:\n        pass\n    finally:\n"
                "        import importlib.metadata as md\n"
                "    return md.entry_points()\n"
            ),
            "entry-points-api",
        ),
        (
            (
                "from importlib import metadata as md\n\ndef load():\n"
                "    def helper():\n        md = None\n\n"
                "    return md.entry_points()\n"
            ),
            "entry-points-api",
        ),
        (
            (
                "from importlib import metadata as md\n\n"
                "def load(md=md.entry_points()):\n    pass\n"
            ),
            "entry-points-api",
        ),
        (
            (
                "from importlib import metadata as md\n\n"
                "@md.entry_points()\ndef load(md):\n    pass\n"
            ),
            "entry-points-api",
        ),
        (
            (
                "from importlib import metadata as md\n\n"
                "load = lambda md=md.entry_points(): md\n"
            ),
            "entry-points-api",
        ),
        (
            (
                "from importlib import metadata as md\n\n"
                "def load(callback=lambda md: None):\n"
                "    return md.entry_points()\n"
            ),
            "entry-points-api",
        ),
        (
            (
                "from importlib import metadata as md\n\n"
                "values = [x for x in data for y in md.entry_points()]\n"
            ),
            "entry-points-api",
        ),
        (
            (
                "from importlib import metadata as md\n\n"
                "values = [x for x in [y for y in md.entry_points()]]\n"
            ),
            "entry-points-api",
        ),
        ("select = lambda provider: provider\n", "provider-parameter"),
        (
            (
                "from importlib import metadata as md\n\n"
                "names = [md for md in md.entry_points()]\n"
            ),
            "entry-points-api",
        ),
        ("import pluggy\n", "plugin-library"),
        ("from stevedore import extension\n", "plugin-library"),
        ("import pkg_resources\n", "plugin-library"),
        ("def run(provider: str) -> None:\n    pass\n", "provider-parameter"),
        ("def run(engine: str) -> None:\n    pass\n", "provider-parameter"),
        ("def run(*, backend: str) -> None:\n    pass\n", "provider-parameter"),
        ("def run(provider: str, /) -> None:\n    pass\n", "provider-parameter"),
        ('Parameter(name="--engine")\n', "provider-option-literal"),
    ],
)
def test_each_seeded_surface_is_refused(text: str, code: str) -> None:
    """One seeded forbidden surface yields exactly its named code."""
    assert source_violations(text) == [code], f"expected {code!r} for {text!r}"


@pytest.mark.parametrize(
    "text",
    [
        "from importlib.metadata import version\n",
        "def run(replicas: int) -> None:\n    pass\n",
        '"""There is no --provider option in this adapter."""\n',
        "# A comment mentioning --engine is not source metadata.\n",
        "other.entry_points()\n",
        (
            "from importlib import metadata as md\n\n"
            "def load(md):\n    return md.entry_points()\n"
        ),
        (
            "md = object()\n\nclass Loader:\n"
            "    from importlib import metadata as md\n\n"
            "    def load(self):\n        return md.entry_points()\n"
        ),
        (
            "from importlib import metadata as md\n\n"
            "def select(sources):\n"
            "    return [md.entry_points() for md in sources]\n"
        ),
        (
            "from importlib import metadata as md\n\n"
            "def installed_version(name):\n"
            "    return md.version(name)\n\n"
            "def load():\n"
            "    from . import registry as md\n"
            "    return md.entry_points()\n"
        ),
        (
            "from importlib import metadata as md\n\n"
            "def load(value):\n"
            "    match value:\n"
            "        case {'loader': md}:\n"
            "            return md.entry_points()\n"
        ),
        (
            "from importlib import metadata as md\n\n"
            "def load():\n"
            "    try:\n"
            "        pass\n"
            "    except LookupError as md:\n"
            "        return md.entry_points()\n"
        ),
    ],
)
def test_legitimate_source_is_accepted(text: str) -> None:
    """Metadata reads, other parameters, and prose are not violations."""
    assert not source_violations(text), f"legitimate source was refused: {text!r}"


def test_an_entry_point_group_is_refused() -> None:
    """A provider entry-point group is refused."""
    pyproject = {"project": {"entry-points": {"khufu.providers": {"x": "y"}}}}
    assert entry_point_violations(pyproject) == ["entry-point-group"], "not refused"


def test_console_scripts_are_allowed() -> None:
    """Console scripts belong in ``[project.scripts]`` and are not a group."""
    pyproject = {"project": {"scripts": {"khufu": "khufu.cli:main"}}}
    assert not entry_point_violations(pyproject), "console scripts must be allowed"


def test_metadata_without_a_project_table_is_accepted() -> None:
    """A document with no project table declares no group."""
    assert not entry_point_violations({}), "empty metadata must be accepted"


def test_relative_imports_and_varargs_are_handled() -> None:
    """Relative imports are not plug-ins; provider varargs are refused."""
    relative = source_violations("from . import sibling\n")
    assert not relative, relative
    vararg = source_violations("def run(*provider: str) -> None:\n    pass\n")
    assert vararg == ["provider-parameter"], vararg
    kwarg = source_violations("def run(**engine: str) -> None:\n    pass\n")
    assert kwarg == ["provider-parameter"], kwarg
