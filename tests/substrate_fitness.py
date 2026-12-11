"""Pure fitness rules that refuse a cluster-provider plug-in surface.

ADR 0002 fixes one kind on rootless Podman; forbidden extension surfaces fail.
Lexical scope resolution lives in `tests.substrate_scopes`.
"""

import ast
import collections.abc as cabc

from tests.substrate_scopes import has_entry_points_access, parameter_names

PROVIDER_PARAMETERS = frozenset({"provider", "engine", "backend"})
PLUGIN_MODULES = ("pluggy", "stevedore", "pkg_resources")
FORBIDDEN_OPTIONS = frozenset({"--provider", "--engine"})
_BODY_NODES = (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)


def _is_plugin_module(module: str | None) -> bool:
    """Return whether *module* is a plug-in library or its submodule.

    Returns
    -------
    bool
    """
    return module is not None and any(
        module == library or module.startswith(f"{library}.")
        for library in PLUGIN_MODULES
    )


def _parameter_violations(arguments: ast.arguments) -> set[str]:
    """Return codes for forbidden provider-style parameter names.

    Returns
    -------
    set[str]
    """
    names = parameter_names(arguments)
    return {"provider-parameter"} if names & PROVIDER_PARAMETERS else set()


def _docstring_nodes(tree: ast.AST) -> set[int]:
    """Return the identities of string constants used as docstrings.

    Returns
    -------
    set[int]
    """
    return {
        id(statement.value)
        for node in ast.walk(tree)
        if isinstance(node, _BODY_NODES)
        for statement in node.body[:1]
        if isinstance(statement, ast.Expr)
        and isinstance(statement.value, ast.Constant)
        and isinstance(statement.value.value, str)
    }


def entry_point_violations(
    pyproject: cabc.Mapping[str, object],
) -> list[str]:
    """Return violations for provider entry-point groups in package metadata.

    Returns
    -------
    list[str]

    Examples
    --------
    >>> entry_point_violations({"project": {"entry-points": {}}})
    ['entry-point-group']
    """
    project = pyproject.get("project")
    is_group = isinstance(project, cabc.Mapping) and "entry-points" in project
    return ["entry-point-group"] if is_group else []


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
    if not isinstance(node, ast.Constant) or not isinstance(node.value, str):
        return False
    return node.value in FORBIDDEN_OPTIONS and id(node) not in docstrings


def _node_violations(node: ast.AST, docstrings: set[int]) -> set[str]:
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
        case ast.FunctionDef() | ast.AsyncFunctionDef() | ast.Lambda():
            return _parameter_violations(node.args)
        case ast.Constant() if _is_forbidden_option(node, docstrings):
            return {"provider-option-literal"}
        case _:
            return set()


def source_violations(text: str) -> list[str]:
    """Return the provider plug-in surfaces in one Python source text.

    Returns
    -------
    list[str]

    Docstrings and comments never reach the tree, so prose is not a violation.

    Examples
    --------
    >>> source_violations("import pluggy")
    ['plugin-library']
    """
    tree = ast.parse(text)
    docstrings = _docstring_nodes(tree)
    codes: set[str] = set()
    for node in ast.walk(tree):
        codes |= _node_violations(node, docstrings)
    if has_entry_points_access(tree):
        codes.add("entry-points-api")
    return sorted(codes)
