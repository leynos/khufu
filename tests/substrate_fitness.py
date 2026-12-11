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
_SCOPE_NODES = (
    ast.Module,
    ast.ClassDef,
    ast.FunctionDef,
    ast.AsyncFunctionDef,
    ast.Lambda,
)
_DEFINITION_NODES = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
_BODY_NODES = (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)
_COMPREHENSION_NODES = (ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)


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


def _nested_statements(node: ast.AST) -> list[ast.stmt]:
    """Return the statements in the same scope nested under *node*.

    Returns
    -------
    list[ast.stmt]
    """
    if isinstance(node, (*_DEFINITION_NODES, ast.Lambda)):
        return []
    statements: list[ast.stmt] = []
    for child in ast.iter_child_nodes(node):
        if isinstance(child, ast.stmt):
            statements.append(child)
        else:
            statements.extend(_nested_statements(child))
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
    return _Aliases(frozenset(metadata), frozenset(importlib))


def _bound_names(node: ast.AST) -> set[str]:
    """Return the names bound in one scope, excluding nested scopes.

    Returns
    -------
    set[str]
    """
    names: set[str] = set()
    for child in ast.iter_child_nodes(node):
        match child:
            case ast.FunctionDef() | ast.AsyncFunctionDef() | ast.ClassDef():
                names.add(child.name)
                continue
            case _ if isinstance(child, (ast.Lambda, *_COMPREHENSION_NODES)):
                continue
            case ast.Name(ctx=ast.Store()):
                names.add(child.id)
        names |= _bound_names(child)
    return names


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
    return names | _bound_names(node)


def _scope_aliases(statements: cabc.Iterable[ast.stmt]) -> _Aliases:
    """Return the importlib aliases defined in one scope.

    Returns
    -------
    _Aliases
    """
    aliases = _Aliases(frozenset(), frozenset())
    for statement in statements:
        found = _import_aliases(statement)
        if not found.metadata and not found.importlib:
            found = _scope_aliases(_nested_statements(statement))
        aliases = _Aliases(
            aliases.metadata | found.metadata,
            aliases.importlib | found.importlib,
        )
    return aliases


@dc.dataclass(frozen=True, slots=True)
class _Scope:
    """One lexical scope's kind, import aliases, and local bindings."""

    kind: str
    aliases: _Aliases
    locals: frozenset[str]


def _name_kind(name: str, scopes: cabc.Sequence[_Scope]) -> str | None:
    """Return how *name* resolves: ``metadata``, ``importlib``, or none.

    Returns
    -------
    str | None
    """
    in_function = False
    for scope in reversed(scopes):
        in_function = in_function or scope.kind == "function"
        if scope.kind == "class" and in_function:
            continue
        if name in scope.aliases.metadata:
            return "metadata"
        if name in scope.aliases.importlib:
            return "importlib"
        if name in scope.locals:
            return None
    return None


def _is_metadata_entry_points(
    node: ast.Attribute, scopes: cabc.Sequence[_Scope]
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
            return _name_kind(name, scopes) == "metadata"
        case ast.Attribute(attr="metadata", value=ast.Name(id=name)):
            return _name_kind(name, scopes) in {"metadata", "importlib"}
        case _:
            return False


def _scan_attributes(node: ast.AST, scopes: list[_Scope]) -> bool:
    """Return whether source accesses ``importlib.metadata.entry_points``.

    Returns
    -------
    bool
    """
    if isinstance(node, _SCOPE_NODES):
        kind = "module" if isinstance(node, ast.Module) else "function"
        if isinstance(node, ast.ClassDef):
            kind = "class"
        body = node.body if isinstance(node, _BODY_NODES) else []
        local_names = (
            frozenset(_local_names(node))
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda))
            else frozenset()
        )
        scopes = [
            *scopes,
            _Scope(kind, _scope_aliases(body), local_names),
        ]
    if isinstance(node, ast.Attribute) and _is_metadata_entry_points(node, scopes):
        return True
    return any(_scan_attributes(child, scopes) for child in ast.iter_child_nodes(node))


def _has_entry_points_access(tree: ast.Module) -> bool:
    """Return whether source accesses ``importlib.metadata.entry_points``.

    Returns
    -------
    bool
    """
    return _scan_attributes(tree, [])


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
