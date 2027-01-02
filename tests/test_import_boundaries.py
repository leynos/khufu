"""Protect the inward dependency rules for every Khufu source file."""

import ast
import tempfile
from pathlib import Path

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from tests import import_boundaries as rules
from tests.substrate_fitness import source_violations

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
    violations = rules.scan(PACKAGE)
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
        ("import pty as terminal", "pty"),
        ("import rich.console", "rich.console"),
        ("from cyclopts import App", "cyclopts"),
    ],
)
def test_domain_dependencies(source: str, expected: str) -> None:
    """Aliases and local scopes do not excuse an outward dependency."""
    result = rules.violations(Path("domain/__init__.py"), f"if True:\n    {source}")
    expected_edge = (f"khufu/domain/__init__.py:2: domain imports {expected}",)
    assert result == expected_edge, "Expected the original module and source line"


@pytest.mark.parametrize("layer", [layer for layer in LAYERS if layer != "tui"])
@pytest.mark.parametrize(
    "source",
    [
        "import espresso",
        "from khufu import tui",
        "import textual",
        "from rich.console import Console",
        "import curses",
        "import termios",
        "import prompt_toolkit",
        "import tty",
        "import pty",
    ],
)
def test_terminal_isolation(layer: str, source: str) -> None:
    """A machine client must not import the terminal implementation indirectly."""
    assert rules.violations(Path(layer, "client.py"), source), "Terminal leak"


@pytest.mark.parametrize(
    ("path", "source"),
    [
        ("domain/items.py", "import logging_helpers, espressology"),
        ("domain/items.py", "from concurrent.futures import ThreadPoolExecutor"),
        ("domain/items.py", "from os import PathLike"),
        ("domain/items.py", "from . import adapters"),
        ("domain/nested/__init__.py", "from .. import rules"),
        ("ports/jobs.py", "from khufu.domain import Job"),
        ("adapters/jobs.py", "from khufu.ports import Clock"),
        ("application/run.py", "from .. import ports"),
        ("cli/main.py", "from khufu.application import submit"),
        ("tui/app.py", "import espresso, khufu.tui.views"),
        ("tui/view.py", "import curses, textual, rich.console, termios, tty, pty"),
        ("cli/options.py", "import cyclopts"),
        ("adapters/runner.py", "import cuprum"),
        ("adapters/cluster.py", "from kubernetes import client"),
        ("ports/cluster.py", "import kubernetes_helpers"),
        ("schemas/plan.py", "from khufu.domain import Plan"),
        ("platform/lock.py", "from khufu.domain import Lock"),
        ("application/plan.py", "from khufu import platform, schemas"),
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
    expected_edge = ("khufu/domain/nested/job.py:2: domain imports khufu.adapters",)
    assert result == expected_edge, "Resolve from the containing package"


def test_entry_point_reports_every_terminal_edge() -> None:
    """Root-level launchers must keep both direct and local imports lazy."""
    result = rules.violations(
        Path("__main__.py"), "import os, espresso.views\nfrom . import tui"
    )
    expected_edges = (
        "khufu/__main__.py:1: root imports espresso.views",
        "khufu/__main__.py:2: root imports khufu.tui",
    )
    assert result == expected_edges, "Report all terminal edges in order"


@pytest.mark.parametrize(
    "source",
    [
        "from multiprocessing import Process",
        "from multiprocessing.context import SpawnProcess",
        "from concurrent.futures import ProcessPoolExecutor as Pool",
        "import concurrent.futures.process",
        "from concurrent.futures import process",
        "from os import popen",
        "from os import system as run",
        "from os import posix_spawnp",
        "from os import fork",
        "from os import execve",
        "from os import spawnlpe",
        "from pty import spawn",
        "from asyncio import *",
        "from concurrent.futures import *",
        "import asyncio.subprocess as child",
        "from asyncio import subprocess",
        "from asyncio.subprocess import Process",
        "from asyncio import create_subprocess_exec as launch",
        "from asyncio import create_subprocess_shell",
    ],
)
def test_process_imports(source: str) -> None:
    """Keep process execution out of the domain without banning asyncio."""
    path = Path("domain/job.py")
    assert rules.violations(path, source), "Process dependency accepted"
    allowed = rules.violations(path, "from asyncio import Event")
    assert not allowed, "Unrelated asyncio primitives must remain available"


@pytest.mark.parametrize(
    "layer",
    ["application", "cli", "domain", "platform", "ports", "schemas", "skills", "tui"],
)
@pytest.mark.parametrize("client", ["kubernetes", "kubernetes_asyncio"])
def test_cluster_clients_stay_in_adapters(layer: str, client: str) -> None:
    """Only an adapter may depend on a concrete cluster client."""
    result = rules.violations(
        Path(layer, "cluster.py"), f"from {client}.client import CoreV1Api"
    )
    expected = (f"khufu/{layer}/cluster.py:1: {layer} imports {client}.client",)
    assert result == expected, "Kubernetes client accepted outside adapters"


def test_root_modules_exclude_cluster_clients() -> None:
    """A module outside every package cannot hold a cluster client."""
    result = rules.violations(Path("cluster.py"), "import kubernetes")
    assert len(result) == 1, "Kubernetes client accepted in a root module"
    assert result[0].endswith("imports kubernetes"), "Wrong dependency reported"


_LAYER_CASES = [
    ("application", ("adapters", "cli", "tui")),
    ("ports", ("application", "adapters", "cli", "tui")),
    ("adapters", ("application", "cli", "tui")),
    ("cli", ("adapters", "tui")),
    ("tui", ("adapters", "cli")),
    ("schemas", ("application", "adapters", "cli", "tui")),
    ("platform", ("application", "adapters", "cli", "tui")),
]


@pytest.mark.parametrize(("layer", "forbidden"), _LAYER_CASES)
def test_outward_dependencies(layer: str, forbidden: tuple[str, ...]) -> None:
    """No client may bypass application services by importing an adapter."""
    source = "\n".join(f"from .. import {name}" for name in forbidden)
    path = Path(layer, "job.py")
    expected = tuple(
        f"khufu/{path}:{line}: {layer} imports khufu.{name}"
        for line, name in enumerate(forbidden, 1)
    )
    assert rules.violations(path, source) == expected, "Unexpected outward edge"


def test_scan_rejects_empty_root(tmp_path: Path) -> None:
    """A misdirected lint check cannot succeed without scanning sources."""
    with pytest.raises(ValueError, match="No Python modules"):
        rules.scan(tmp_path)


def test_scan_collects_nested_violations(tmp_path: Path) -> None:
    """A safe module cannot mask violations in other files."""
    nested = tmp_path / "domain" / "plans"
    nested.mkdir(parents=True)
    (nested / "safe.py").write_text("import json", encoding="utf-8")
    (nested / "job.py").write_text("import logging", encoding="utf-8")
    (nested / "__init__.py").write_text("from ... import cli", encoding="utf-8")
    expected = (
        "khufu/domain/plans/__init__.py:1: domain imports khufu.cli",
        "khufu/domain/plans/job.py:1: domain imports logging",
    )
    assert rules.scan(tmp_path) == expected, "Missing or unordered diagnostics"


def test_shadowing_does_not_hide_an_outward_import() -> None:
    """Distinguish a real static dependency from unrelated local attributes."""
    source = """import khufu.adapters as metadata
match payload:
    case {"item": item, **metadata}:
        item.details.entry_points()
"""
    expected = ("khufu/domain/job.py:1: domain imports khufu.adapters",)
    result = rules.violations(Path("domain/job.py"), source)
    assert result == expected, "Rebinding hid an adapter import"
    assert not source_violations(source), "Unrelated attribute flagged as provider API"


_COMPONENT = st.from_regex(r"mod_[a-z]{1,6}", fullmatch=True)


@given(st.lists(_COMPONENT, max_size=6))
def test_generated_relative_levels(parts: list[str]) -> None:
    """One dot stays in the current package and each extra dot climbs once."""
    ancestors = ["khufu", *parts]
    package = ".".join(ancestors)
    for level in range(1, len(ancestors) + 1):
        node = ast.ImportFrom(
            module="leaf", names=[ast.alias(name="item")], level=level
        )
        expected = ".".join([*ancestors, "leaf"])
        assert rules._targets(node, package) == (expected,), "Wrong relative target"
        ancestors.pop()
    invalid = ast.ImportFrom(module="leaf", names=[], level=len(parts) + 2)
    with pytest.raises(ImportError, match="beyond top-level package"):
        rules._targets(invalid, package)


@given(st.sampled_from(sorted(rules.DOMAIN_EXCLUSIONS)), _COMPONENT)
def test_generated_component_matches(root: str, suffix: str) -> None:
    """Only complete dependency components cross the domain boundary."""
    for name in (f"{root}.{suffix}", f"{root}_{suffix}.child"):
        forbidden = name.split(".", maxsplit=1)[0] == root
        assert rules._forbidden("domain", name) == forbidden, "Incorrect prefix match"


@pytest.mark.parametrize(("layer", "forbidden"), _LAYER_CASES)
@given(module=_COMPONENT)
def test_generated_layer_pairs(
    layer: str, forbidden: tuple[str, ...], module: str
) -> None:
    """Check all destinations in both import forms against the independent table."""
    path = Path(layer, "source.py")
    for destination in LAYERS:
        target = f"khufu.{destination}.{module}"
        diagnostic = f"khufu/{path}:1: {layer} imports {target}"
        expected = (diagnostic,) if destination in forbidden else ()
        for prefix in ("khufu.", ".."):
            source = f"from {prefix}{destination}.{module} import value"
            assert rules.violations(path, source) == expected, "Layer policy changed"


@given(st.dictionaries(_COMPONENT, st.sampled_from(LAYERS), min_size=1, max_size=5))
@settings(deadline=None)
def test_generated_package_trees(routes: dict[str, str]) -> None:
    """Compare the scanner with a manifest built independently of traversal."""
    expected = []
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        for name, destination in routes.items():
            package = root / "domain" / name
            package.mkdir(parents=True)
            source = f"from . import sibling\nfrom ... import {destination}\n"
            (package / "__init__.py").write_text(source, encoding="utf-8")
            (package / "sibling.py").write_text("import logging", encoding="utf-8")
            prefix = f"khufu/domain/{name}"
            if destination != "domain":
                expected.append(
                    f"{prefix}/__init__.py:2: domain imports khufu.{destination}"
                )
            expected.append(f"{prefix}/sibling.py:1: domain imports logging")
        result = rules.scan(root)
        assert result == tuple(sorted(expected)), "Unexpected package diagnostics"
        assert rules.scan(root) == result, "Repeated scan changed ordering"


def test_nested_dependency_order() -> None:
    """A later top-level import must not precede an earlier nested import."""
    source = "def run():\n    import logging\nimport subprocess\n"
    assert rules.violations(Path("domain/job.py"), source) == (
        "khufu/domain/job.py:2: domain imports logging",
        "khufu/domain/job.py:3: domain imports subprocess",
    ), "Diagnostics must follow source order across scopes"


def test_workspace_policy_independent_of_envelope() -> None:
    """Workspace discovery may decode declarations but cannot select CLI exits."""
    source = (PACKAGE / "application/workspace.py").read_text(encoding="utf-8")
    forbidden = {"khufu.schemas.envelope", "khufu.schemas.workspace.WorkspaceError"}
    for node in ast.walk(ast.parse(source)):
        if not isinstance(node, ast.Import | ast.ImportFrom):
            continue
        targets = set(rules._targets(node, "khufu.application"))
        if isinstance(node, ast.ImportFrom):
            (base,) = rules._targets(node, "khufu.application")
            targets.update(f"{base}.{name.name}" for name in node.names)
        assert not targets & forbidden, "Workspace policy imported a CLI diagnostic"
