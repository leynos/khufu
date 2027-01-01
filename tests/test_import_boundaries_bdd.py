"""Exercise the same static check that runs during lint."""

from pathlib import Path

from pytest_bdd import given, parsers, scenarios, then, when

from tests.import_boundaries import scan

scenarios("features/import_boundaries.feature")


@given(
    parsers.parse("a {layer} module importing {dependency}"), target_fixture="package"
)
def example_import(tmp_path: Path, layer: str, dependency: str) -> Path:
    """Build the example module from the requested layer and dependency.

    Returns
    -------
    Path
    """
    paths = {
        "domain": "domain/plan.py",
        "terminal": "tui/inspect.py",
        "nested": "domain/jobs/__init__.py",
    }
    sources = {
        "an adapter": "from khufu.adapters import cluster",
        "a relative adapter": "from ...adapters import cluster",
        "an aliased logger": "def start():\n    import logging as log",
        "espresso": "import espresso",
    }
    package = tmp_path / "khufu"
    module = package / Path(paths[layer])
    module.parent.mkdir(parents=True)
    module.write_text(sources[dependency], encoding="utf-8")
    return package


@when("its imports are checked", target_fixture="problems")
def inspect_module(package: Path) -> tuple[str, ...]:
    """Run the lint rule.

    Returns
    -------
    tuple[str, ...]
    """
    return scan(package)


@then(parsers.parse('the only diagnostic is "{diagnostic}"'))
def check_diagnostic(problems: tuple[str, ...], diagnostic: str) -> None:
    """Match the exact source location and resolved dependency."""
    assert problems == (diagnostic,), "Unexpected boundary diagnostics"


@then("no boundary is crossed")
def check_terminal(problems: tuple[str, ...]) -> None:
    """Allow the terminal library inside the inspector."""
    assert not problems, "TUI imports must remain available"
