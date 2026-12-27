"""Protect the inward dependency rules for every Khufu source file."""

from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import strategies as st

from tests import import_boundaries as rules

PACKAGE = Path(__file__).resolve().parents[1] / "khufu"
LAYERS = (
    "domain",
    "application",
    "ports",
    "adapters",
    "cli",
    "tui",
    "schemas",
    "platform",
    "skills",
)


def test_package_layout() -> None:
    """The check cannot succeed on an empty or incomplete package."""
    missing = [
        layer for layer in LAYERS if not (PACKAGE / layer / "__init__.py").is_file()
    ]
    assert not missing, f"Missing Khufu packages: {missing}"


def test_production_dependencies() -> None:
    """Include nested modules, initializers and top-level entry points."""
    violations = [
        problem
        for path in sorted(PACKAGE.rglob("*.py"))
        for problem in rules.violations(
            path.relative_to(PACKAGE), path.read_text(encoding="utf-8")
        )
    ]
    assert not violations, "\n".join(violations)


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        ("import os, logging as log", "logging"),
        ("from subprocess import run", "subprocess"),
        ("from khufu import adapters", "khufu.adapters"),
        ("from .. import adapters as external", "khufu.adapters"),
        ("from ..adapters import cluster", "khufu.adapters"),
        ("from khufu.ports import Clock", "khufu.ports"),
        ("import khufu.application", "khufu.application"),
        ("import khufu.cli", "khufu.cli"),
        ("import khufu.tui", "khufu.tui"),
        ("import kubernetes.client", "kubernetes.client"),
        ("from femtologging import Logger", "femtologging"),
        ("import cuprum", "cuprum"),
        ("import curses", "curses"),
        ("import rich.console", "rich.console"),
        ("from cyclopts import App", "cyclopts"),
    ],
)
def test_domain_dependencies(source: str, expected: str) -> None:
    """Aliases and local scopes do not excuse an outward dependency."""
    result = rules.violations(Path("domain/__init__.py"), f"if True:\n    {source}")
    assert result == (f"khufu/domain/__init__.py:2: domain imports {expected}",), (
        "Expected the original module and source line"
    )


@pytest.mark.parametrize("layer", [layer for layer in LAYERS if layer != "tui"])
@pytest.mark.parametrize("source", ["import espresso", "from khufu import tui"])
def test_terminal_isolation(layer: str, source: str) -> None:
    """A machine client must not import the terminal implementation indirectly."""
    assert rules.violations(Path(layer, "client.py"), source), "Terminal leak"


@pytest.mark.parametrize(
    ("path", "source"),
    [
        ("domain/items.py", "import logging_helpers, espressology"),
        ("domain/items.py", "from . import adapters"),
        ("domain/nested/__init__.py", "from .. import rules"),
        ("ports/jobs.py", "from khufu.domain import Job"),
        ("adapters/jobs.py", "from khufu.ports import Clock"),
        ("application/run.py", "from .. import ports"),
        ("cli/main.py", "from khufu.application import submit"),
        ("tui/app.py", "import espresso, khufu.tui.views"),
    ],
)
def test_allowed_edges(path: str, source: str) -> None:
    """Match complete names and permit inward imports."""
    assert not rules.violations(Path(path), source), "Valid dependency rejected"


@given(st.from_regex(r"alias_[a-z]{1,20}", fullmatch=True))
def test_nested_relative_alias(alias: str) -> None:
    """Changing an alias never hides a dependency."""
    source = f"def run():\n    from ... import adapters as {alias}"
    result = rules.violations(Path("domain/nested/job.py"), source)
    assert result == ("khufu/domain/nested/job.py:2: domain imports khufu.adapters",), (
        "Resolve from the containing package"
    )


def test_entry_point_reports_every_terminal_edge() -> None:
    """Root-level launchers must keep both direct and local imports lazy."""
    result = rules.violations(
        Path("__main__.py"), "import os, espresso.views\nfrom . import tui"
    )
    assert result == (
        "khufu/__main__.py:1: root imports espresso.views",
        "khufu/__main__.py:2: root imports khufu.tui",
    ), "Report every terminal dependency in source order"


@pytest.mark.parametrize(
    "source",
    [
        "import asyncio.subprocess as child",
        "from asyncio import subprocess",
        "from asyncio.subprocess import Process",
        "from asyncio import create_subprocess_exec as launch",
        "from asyncio import create_subprocess_shell",
    ],
)
def test_async_process_imports(source: str) -> None:
    """Keep process execution out of the domain without banning asyncio."""
    assert rules.violations(Path("domain/job.py"), source), (
        "Process dependency accepted"
    )
    assert not rules.violations(Path("domain/job.py"), "from asyncio import Event"), (
        "Unrelated asyncio primitives must remain available"
    )


@pytest.mark.parametrize(
    ("layer", "forbidden"),
    [
        ("application", ("adapters", "cli", "tui")),
        ("ports", ("application", "adapters", "cli", "tui")),
        ("adapters", ("application", "cli", "tui")),
        ("cli", ("adapters", "tui")),
        ("tui", ("adapters", "cli")),
    ],
)
def test_outward_dependencies(layer: str, forbidden: tuple[str, ...]) -> None:
    """No client may bypass application services by importing an adapter."""
    source = "\n".join(f"from .. import {name}" for name in forbidden)
    path = Path(layer, "job.py")
    assert rules.violations(path, source) == tuple(
        f"khufu/{path}:{line}: {layer} imports khufu.{name}"
        for line, name in enumerate(forbidden, 1)
    ), "Unexpected outward edge"
