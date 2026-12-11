"""Pure fitness rules that refuse a cluster-provider plug-in surface.

ADR 0002 fixes one kind on rootless Podman; these rules fail on the forbidden
extension surface in package metadata or source.
"""

import ast
import collections.abc as cabc
import dataclasses as dc

PROVIDER_PARAMETERS = frozenset({"provider", "engine", "backend"})
PLUGIN_MODULES = ("pluggy", "stevedore", "pkg_resources")
FORBIDDEN_OPTIONS = frozenset({"--provider", "--engine"})
_DEFINITION_NODES = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
_BODY_NODES = (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)
_COMPREHENSION_NODES = (ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)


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


def _parameter_names(arguments: ast.arguments) -> set[str]:
    """Return the direct parameter names of one argument list.

    Nested lambda parameters in defaults are excluded.

    Returns
    -------
    set[str]
    """
    return {
        argument.arg
        for argument in (
            *arguments.posonlyargs,
            *arguments.args,
            *arguments.kwonlyargs,
            arguments.vararg,
            arguments.kwarg,
        )
        if argument is not None
    }


def _parameter_violations(arguments: ast.arguments) -> set[str]:
    """Return codes for forbidden provider-style parameter names.

    Returns
    -------
    set[str]
    """
    names = _parameter_names(arguments)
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


@dc.dataclass(frozen=True, slots=True)
class _Aliases:
    """The importlib names visible at module scope."""

    metadata: frozenset[str]
    importlib: frozenset[str]


_EMPTY_ALIASES = _Aliases(frozenset(), frozenset())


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


def _local_names(node: ast.FunctionDef | ast.AsyncFunctionDef | ast.Lambda) -> set[str]:
    """Return the names bound locally by a function or lambda.

    Returns
    -------
    set[str]
    """
    return _parameter_names(node.args) | _bound_names(node)


def _scope_aliases(statements: cabc.Iterable[ast.stmt]) -> _Aliases:
    """Return the importlib aliases defined in one scope.

    Returns
    -------
    _Aliases
    """
    seen = _Aliases(frozenset(), frozenset())
    for statement in statements:
        found = _import_aliases(statement)
        if not found.metadata and not found.importlib:
            found = _scope_aliases(_nested_statements(statement))
        seen = _Aliases(
            seen.metadata | found.metadata,
            seen.importlib | found.importlib,
        )
    return seen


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


def _scope_body_parts(
    node: ast.Module | ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef,
    kind: str,
    local_names: frozenset[str],
) -> tuple[cabc.Sequence[ast.AST], cabc.Sequence[ast.AST], _Scope]:
    """Return a module or definition's headers, body, and lexical frame.

    Returns
    -------
    tuple[cabc.Sequence[ast.AST], cabc.Sequence[ast.AST], _Scope]
    """
    body_ids = {id(statement) for statement in node.body}
    header = [c for c in ast.iter_child_nodes(node) if id(c) not in body_ids]
    return header, node.body, _Scope(kind, _scope_aliases(node.body), local_names)


def _comprehension_parts(
    node: ast.ListComp | ast.SetComp | ast.DictComp | ast.GeneratorExp,
) -> tuple[cabc.Sequence[ast.AST], cabc.Sequence[ast.AST], _Scope]:
    """Return a comprehension's outermost iterable, remainder, and frame.

    Returns
    -------
    tuple[cabc.Sequence[ast.AST], cabc.Sequence[ast.AST], _Scope]
    """
    outermost = node.generators[0].iter
    bound = frozenset(
        name.id
        for generator in node.generators
        for name in ast.walk(generator.target)
        if isinstance(name, ast.Name)
    )
    rest = [child for child in ast.iter_child_nodes(node) if child is not outermost]
    return [outermost], rest, _Scope("function", _EMPTY_ALIASES, bound)


def _scope_parts(
    node: ast.AST,
) -> tuple[cabc.Sequence[ast.AST], cabc.Sequence[ast.AST], _Scope | None]:
    """Return a node's enclosing-scope children, body, and lexical frame.

    Decorators, defaults, annotations, bases, and outer iterables run first.

    Returns
    -------
    tuple[cabc.Sequence[ast.AST], cabc.Sequence[ast.AST], _Scope | None]
    """
    match node:
        case ast.Module():
            return _scope_body_parts(node, "module", frozenset())
        case ast.ClassDef():
            return _scope_body_parts(node, "class", frozenset())
        case ast.FunctionDef() | ast.AsyncFunctionDef():
            return _scope_body_parts(node, "function", frozenset(_local_names(node)))
        case ast.Lambda():
            frame = _Scope("function", _EMPTY_ALIASES, frozenset(_local_names(node)))
            return [node.args], [node.body], frame
        case ast.ListComp() | ast.SetComp() | ast.DictComp() | ast.GeneratorExp():
            return _comprehension_parts(node)
        case _:
            return list(ast.iter_child_nodes(node)), [], None


def _scan_attributes(node: ast.AST, scopes: list[_Scope]) -> bool:
    """Return whether source accesses ``importlib.metadata.entry_points``.

    Returns
    -------
    bool
    """
    if isinstance(node, ast.Attribute) and _is_metadata_entry_points(node, scopes):
        return True
    header, body, frame = _scope_parts(node)
    if any(_scan_attributes(child, scopes) for child in header):
        return True
    inner = scopes if frame is None else [*scopes, frame]
    return any(_scan_attributes(child, inner) for child in body)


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

    Docstrings and comments never reach the tree, so prose is not a violation.

    Returns
    -------
    list[str]
    """
    tree = ast.parse(text)
    docstrings = _docstring_nodes(tree)
    codes: set[str] = set()
    for node in ast.walk(tree):
        codes |= _node_violations(node, docstrings)
    if _scan_attributes(tree, []):
        codes.add("entry-points-api")
    return sorted(codes)
