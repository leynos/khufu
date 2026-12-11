"""Lexical scope analysis for the substrate fitness rules.

The fitness rules resolve `importlib.metadata` aliases the way Python does:
parameters, imports, match captures, exception targets, comprehensions, and
nested scopes shadow outer names. This module owns that analysis;
`tests.substrate_fitness` composes it with the provider-surface checks.
"""

import ast
import dataclasses as dc

_DEFINITION_NODES = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
_COMPREHENSION_NODES = (ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)


@dc.dataclass(frozen=True, slots=True)
class _Aliases:
    """The importlib names visible at module scope."""

    metadata: frozenset[str]
    importlib: frozenset[str]


_EMPTY_ALIASES = _Aliases(frozenset(), frozenset())


def parameter_names(arguments: ast.arguments) -> set[str]:
    """Return the direct parameter names of one argument list.

    Returns
    -------
    set[str]

    Examples
    --------
    >>> arguments = ast.parse("def f(a, *b, c=1, **d): pass").body[0].args
    >>> sorted(parameter_names(arguments))
    ['a', 'b', 'c', 'd']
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
        if (name := _binding_name(child)) is not None:
            names.add(name)
        names |= _bound_names(child)
    return names


def _binding_name(node: ast.AST) -> str | None:
    """Return the name a statement, pattern, or import binds directly.

    Returns
    -------
    str | None
    """
    match node:
        case ast.alias(name=alias_name, asname=asname):
            return asname or alias_name.split(".")[0]
        case ast.ExceptHandler(name=str() as target):
            return target
        case (
            ast.MatchAs(name=str() as captured) | ast.MatchStar(name=str() as captured)
        ):
            return captured
        case ast.MatchMapping(rest=str() as rest):
            return rest
        case ast.Name(ctx=ast.Store()):
            return node.id
        case _:
            return None


def _local_names(node: ast.FunctionDef | ast.AsyncFunctionDef | ast.Lambda) -> set[str]:
    """Return the names bound locally by a function or lambda.

    Returns
    -------
    set[str]
    """
    return parameter_names(node.args) | _bound_names(node)


def _scope_aliases(statements: list[ast.stmt]) -> _Aliases:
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


def _name_kind(name: str, scopes: list[_Scope]) -> str | None:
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


def _is_metadata_entry_points(node: ast.Attribute, scopes: list[_Scope]) -> bool:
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
) -> tuple[list[ast.AST], list[ast.AST], _Scope]:
    """Return a module or definition's headers, body, and lexical frame.

    Returns
    -------
    tuple[list[ast.AST], list[ast.AST], _Scope]
    """
    body_ids = {id(statement) for statement in node.body}
    header = [c for c in ast.iter_child_nodes(node) if id(c) not in body_ids]
    body = [*node.body]
    return header, body, _Scope(kind, _scope_aliases(node.body), local_names)


def _comprehension_parts(
    node: ast.ListComp | ast.SetComp | ast.DictComp | ast.GeneratorExp,
) -> tuple[list[ast.AST], list[ast.AST], _Scope]:
    """Return a comprehension's outermost iterable, remainder, and frame.

    Returns
    -------
    tuple[list[ast.AST], list[ast.AST], _Scope]
    """
    first, *others = node.generators
    bound = frozenset(
        name.id
        for generator in node.generators
        for name in ast.walk(generator.target)
        if isinstance(name, ast.Name)
    )
    elements = [
        child for child in ast.iter_child_nodes(node) if isinstance(child, ast.expr)
    ]
    rest = [
        *elements,
        first.target,
        *first.ifs,
        *(part for generator in others for part in ast.iter_child_nodes(generator)),
    ]
    return [first.iter], rest, _Scope("function", _EMPTY_ALIASES, bound)


def _scope_parts(
    node: ast.AST,
) -> tuple[list[ast.AST], list[ast.AST], _Scope | None]:
    """Return a node's enclosing-scope children, body, and lexical frame.

    Returns
    -------
    tuple[list[ast.AST], list[ast.AST], _Scope | None]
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


def has_entry_points_access(tree: ast.Module) -> bool:
    """Return whether a module accesses ``importlib.metadata.entry_points``.

    Returns
    -------
    bool

    Examples
    --------
    >>> has_entry_points_access(ast.parse("md.entry_points()"))
    False
    """
    return _scan_attributes(tree, [])
