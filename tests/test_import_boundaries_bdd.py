"""Exercise the same static check that runs during lint."""

from pathlib import Path

from pytest_bdd import given, parsers, scenarios, then, when

from tests.import_boundaries import violations

scenarios("features/import_boundaries.feature")


@given(
    parsers.parse("a {layer} module importing {dependency}"), target_fixture="module"
)
def example_import(layer: str, dependency: str) -> tuple[Path, str]:
    """Build the example module from the requested layer and dependency.

    Returns
    -------
    tuple[Path, str]
    """
    paths = {"domain": "domain/plan.py", "terminal": "tui/inspect.py"}
    sources = {
        "an adapter": "from khufu.adapters import cluster",
        "espresso": "import espresso",
    }
    return Path(paths[layer]), sources[dependency]


@when("its imports are checked", target_fixture="problems")
def inspect_module(module: tuple[Path, str]) -> tuple[str, ...]:
    """Run the lint rule.

    Returns
    -------
    tuple[str, ...]
    """
    return violations(*module)


@then("the adapter dependency is reported")
def check_adapter(problems: tuple[str, ...]) -> None:
    """Identify the exact outward edge."""
    expected = ("khufu/domain/plan.py:1: domain imports khufu.adapters",)
    assert problems == expected, "Expected an adapter violation"


@then("no boundary is crossed")
def check_terminal(problems: tuple[str, ...]) -> None:
    """Allow the terminal library inside the inspector."""
    assert not problems, "TUI imports must remain available"
