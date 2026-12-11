"""Fitness rules that refuse a cluster-provider plug-in surface (ADR 0002)."""

import ast
import collections.abc as cabc
import tomllib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
PROVIDER_PARAMETERS = frozenset({"provider", "engine", "backend"})
PLUGIN_MODULES = ("pluggy", "stevedore", "pkg_resources")
FORBIDDEN_OPTIONS = frozenset({"--provider", "--engine"})


def _is_plugin_module(module: str | None) -> bool:
    """Return whether *module* is a plug-in library or its submodule.

    Returns
    -------
    bool
    """
    if module is None:
        return False
    return any(
        module == library or module.startswith(f"{library}.")
        for library in PLUGIN_MODULES
    )


def _parameter_violations(arguments: ast.arguments) -> set[str]:
    """Return codes for forbidden provider-style parameter names.

    Returns
    -------
    set[str]
    """
    names = {
        argument.arg
        for argument in (
            *arguments.posonlyargs,
            *arguments.args,
            *arguments.kwonlyargs,
        )
    }
    if arguments.vararg is not None:
        names.add(arguments.vararg.arg)
    if arguments.kwarg is not None:
        names.add(arguments.kwarg.arg)
    if names & PROVIDER_PARAMETERS:
        return {"provider-parameter"}
    return set()


def _docstring_constant(statement: ast.stmt | None) -> ast.Constant | None:
    """Return the string constant of a docstring statement, if any.

    Returns
    -------
    ast.Constant | None
    """
    if statement is None:
        return None
    if not isinstance(statement, ast.Expr):
        return None
    value = statement.value
    if isinstance(value, ast.Constant) and isinstance(value.value, str):
        return value
    return None


def _node_docstring_id(node: ast.AST) -> int | None:
    """Return the id of a node's docstring constant, if any.

    Returns
    -------
    int | None
    """
    if not isinstance(
        node,
        (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef),
    ):
        return None
    statement = node.body[0] if node.body else None
    constant = _docstring_constant(statement)
    return None if constant is None else id(constant)


def _docstring_nodes(tree: ast.AST) -> set[int]:
    """Return the identities of string constants used as docstrings.

    Returns
    -------
    set[int]
    """
    return {
        identity
        for node in ast.walk(tree)
        if (identity := _node_docstring_id(node)) is not None
    }


def entry_point_violations(
    pyproject: cabc.Mapping[str, object],
) -> list[str]:
    """Return violations for provider entry-point groups in package metadata.

    Returns
    -------
    list[str]
    """
    project = pyproject.get("project")
    if not isinstance(project, cabc.Mapping):
        return []
    if "entry-points" in project:
        return ["entry-point-group"]
    return []


def _import_from_violations(node: ast.ImportFrom) -> set[str]:
    """Return the codes one ``from`` import introduces.

    Returns
    -------
    set[str]
    """
    codes: set[str] = set()
    if node.module == "importlib.metadata" and any(
        alias.name == "entry_points" for alias in node.names
    ):
        codes.add("entry-points-api")
    if _is_plugin_module(node.module):
        codes.add("plugin-library")
    return codes


def _is_forbidden_option(node: ast.AST, docstrings: set[int]) -> bool:
    """Return whether a node is a non-docstring forbidden option literal.

    Returns
    -------
    bool
    """
    if not isinstance(node, ast.Constant):
        return False
    if not isinstance(node.value, str):
        return False
    return node.value in FORBIDDEN_OPTIONS and id(node) not in docstrings


def _import_aliases(node: ast.Import) -> set[str]:
    """Return the ``importlib.metadata`` names bound by an import.

    Returns
    -------
    set[str]
    """
    return {
        alias.asname or "importlib"
        for alias in node.names
        if alias.name == "importlib.metadata"
    }


def _import_from_aliases(node: ast.ImportFrom) -> set[str]:
    """Return the ``importlib.metadata`` names bound by a from-import.

    Returns
    -------
    set[str]
    """
    if node.module != "importlib":
        return set()
    return {
        alias.asname or "metadata" for alias in node.names if alias.name == "metadata"
    }


def _metadata_aliases(tree: ast.AST) -> set[str]:
    """Return the names bound to ``importlib.metadata``.

    Returns
    -------
    set[str]
    """
    aliases: set[str] = set()
    for node in ast.walk(tree):
        match node:
            case ast.Import():
                aliases |= _import_aliases(node)
            case ast.ImportFrom():
                aliases |= _import_from_aliases(node)
    return aliases


def _is_entry_points_attribute(node: ast.Attribute, aliases: set[str]) -> bool:
    """Return whether an attribute is ``importlib.metadata.entry_points``.

    Returns
    -------
    bool
    """
    if node.attr != "entry_points":
        return False
    match node.value:
        case ast.Name(id=name):
            return name in aliases
        case ast.Attribute(attr="metadata", value=ast.Name(id="importlib")):
            return "importlib" in aliases
        case _:
            return False


def _node_violations(
    node: ast.AST, docstrings: set[int], aliases: set[str]
) -> set[str]:
    """Return the codes one syntax-tree node introduces.

    Returns
    -------
    set[str]
    """
    match node:
        case ast.ImportFrom():
            return _import_from_violations(node)
        case ast.Import():
            return (
                {"plugin-library"}
                if any(_is_plugin_module(alias.name) for alias in node.names)
                else set()
            )
        case ast.Attribute():
            return (
                {"entry-points-api"}
                if _is_entry_points_attribute(node, aliases)
                else set()
            )
        case ast.FunctionDef() | ast.AsyncFunctionDef():
            return _parameter_violations(node.args)
        case ast.Constant() if _is_forbidden_option(node, docstrings):
            return {"provider-option-literal"}
        case _:
            return set()


def source_violations(text: str) -> list[str]:
    """Return the provider plug-in surfaces in one Python source text.

    Comments never reach the syntax tree, and docstrings are skipped, so prose
    explaining the absence of `--provider` is not a violation.

    Returns
    -------
    list[str]
    """
    tree = ast.parse(text)
    docstrings = _docstring_nodes(tree)
    aliases = _metadata_aliases(tree)
    codes: set[str] = set()
    for node in ast.walk(tree):
        codes |= _node_violations(node, docstrings, aliases)
    return sorted(codes)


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
