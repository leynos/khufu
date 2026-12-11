"""Pure fitness rules that refuse a cluster-provider plug-in surface.

ADR 0002 fixes the substrate: one kind on rootless Podman adapter and no
provider matrix. These rules fail when package metadata or source introduces
the extension surface the decision forbids.
"""

import ast
import collections.abc as cabc
import dataclasses as dc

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


@dc.dataclass(frozen=True, slots=True)
class _Aliases:
    """The importlib names visible at module scope."""

    metadata: frozenset[str]
    importlib: frozenset[str]
    has_metadata: bool = False


def _nested_statements(node: ast.If | ast.Try) -> list[ast.stmt]:
    """Return the statements in the branches of a compound statement.

    Returns
    -------
    list[ast.stmt]
    """
    statements = [*node.body, *node.orelse]
    if isinstance(node, ast.Try):
        statements.extend(child for handler in node.handlers for child in handler.body)
    return statements


def _import_aliases(statement: ast.stmt) -> _Aliases:
    """Return the importlib aliases one import statement introduces.

    Returns
    -------
    _Aliases
    """
    metadata: set[str] = set()
    importlib: set[str] = set()
    match statement:
        case ast.Import(names=names):
            for alias in names:
                match alias.name:
                    case "importlib.metadata":
                        metadata.add(alias.asname or "importlib")
                    case "importlib":
                        importlib.add(alias.asname or "importlib")
        case ast.ImportFrom(module="importlib", names=names):
            metadata |= {
                alias.asname or "metadata"
                for alias in names
                if alias.name == "metadata"
            }
    return _Aliases(
        frozenset(metadata), frozenset(importlib), has_metadata=bool(metadata)
    )


def _module_aliases(statements: cabc.Iterable[ast.stmt]) -> _Aliases:
    """Return the module-level ``importlib`` aliases.

    Returns
    -------
    _Aliases
    """
    aliases = _Aliases(frozenset(), frozenset(), has_metadata=False)
    for statement in statements:
        found = (
            _module_aliases(_nested_statements(statement))
            if isinstance(statement, (ast.If, ast.Try))
            else _import_aliases(statement)
        )
        aliases = _Aliases(
            aliases.metadata | found.metadata,
            aliases.importlib | found.importlib,
            aliases.has_metadata or found.has_metadata,
        )
    return aliases


def _local_names(
    node: ast.FunctionDef | ast.AsyncFunctionDef | ast.Lambda,
) -> set[str]:
    """Return the names bound locally by a function or lambda.

    Returns
    -------
    set[str]
    """
    names = {
        argument.arg
        for argument in ast.walk(node.args)
        if isinstance(argument, ast.arg)
    }
    names |= {
        child.id
        for child in ast.walk(node)
        if isinstance(child, ast.Name) and isinstance(child.ctx, ast.Store)
    }
    return names


def _is_nested_metadata_entry_point(
    base: ast.Attribute,
    aliases: _Aliases,
    local_names: cabc.Iterable[set[str]],
) -> bool:
    """Return whether a nested attribute names importlib.metadata.entry_points.

    Returns
    -------
    bool
    """
    if base.attr != "metadata" or not aliases.has_metadata:
        return False
    if not isinstance(base.value, ast.Name):
        return False
    name = base.value.id
    if any(name in names for names in local_names):
        return False
    return name in aliases.metadata or name in aliases.importlib


def _is_metadata_entry_points(
    node: ast.Attribute,
    aliases: _Aliases,
    local_names: cabc.Iterable[set[str]],
) -> bool:
    """Return whether an attribute is ``importlib.metadata.entry_points``.

    Returns
    -------
    bool
    """
    if node.attr != "entry_points":
        return False
    match node.value:
        case ast.Name(id=name):
            return name in aliases.metadata and not any(
                name in names for names in local_names
            )
        case ast.Attribute() as base:
            return _is_nested_metadata_entry_point(base, aliases, local_names)
        case _:
            return False


def _scan_attributes(
    node: ast.AST,
    aliases: _Aliases,
    local_names: list[set[str]],
) -> bool:
    """Return whether source accesses ``importlib.metadata.entry_points``.

    Returns
    -------
    bool
    """
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
        local_names = [*local_names, _local_names(node)]
    if isinstance(node, ast.Attribute) and _is_metadata_entry_points(
        node, aliases, local_names
    ):
        return True
    return any(
        _scan_attributes(child, aliases, local_names)
        for child in ast.iter_child_nodes(node)
    )


def _has_entry_points_access(tree: ast.Module) -> bool:
    """Return whether source accesses ``importlib.metadata.entry_points``.

    Returns
    -------
    bool
    """
    return _scan_attributes(tree, _module_aliases(tree.body), [])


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
    codes: set[str] = set()
    for node in ast.walk(tree):
        codes |= _node_violations(node, docstrings)
    if _has_entry_points_access(tree):
        codes.add("entry-points-api")
    return sorted(codes)
