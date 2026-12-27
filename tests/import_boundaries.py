"""Check static Python imports without loading any application modules.

The domain may use its own subpackages but cannot depend on the surrounding
layers. All non-TUI code stays independent of espresso and the inspector.
"""

import ast
import typing as typ
from importlib.util import resolve_name

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from pathlib import Path

OUTWARD = {
    "application": {"adapters", "cli", "tui"},
    "ports": {"application", "adapters", "cli", "tui"},
    "adapters": {"application", "cli", "tui"},
    "cli": {"adapters", "tui"},
    "tui": {"adapters", "cli"},
}
ASYNC_PROCESSES = {
    "asyncio.subprocess",
    "asyncio.create_subprocess_shell",
    "asyncio.create_subprocess_exec",
}

DOMAIN_EXCLUSIONS = frozenset({
    "cuprum",
    "curses",
    "cyclopts",
    "espresso",
    "femtologging",
    "kubernetes",
    "kubernetes_asyncio",
    "logging",
    "prompt_toolkit",
    "rich",
    "subprocess",
    "termios",
    "textual",
    "tty",
})


def _targets(node: ast.Import | ast.ImportFrom, package: str) -> cabc.Iterator[str]:
    """Resolve relative imports and preserve original names before aliasing.

    Yields
    ------
    str
        Each dependency, including submodules imported from the package root.
    """
    if isinstance(node, ast.Import):
        yield from (alias.name for alias in node.names)
        return
    base = resolve_name("." * node.level + (node.module or ""), package)
    if base in {"khufu", "asyncio"}:
        yield from (f"{base}.{alias.name}" for alias in node.names)
    else:
        yield base


def _forbidden(layer: str, target: str) -> bool:
    """Check complete components so that logging_helpers remains distinct.

    Returns
    -------
    bool
        Whether a dependency crosses the static boundary.
    """
    root, _, suffix = target.partition(".")
    internal = suffix.partition(".")[0] if root == "khufu" else ""
    if layer == "domain":
        return (
            root in DOMAIN_EXCLUSIONS
            or target in ASYNC_PROCESSES
            or (root == "khufu" and internal != "domain")
        )
    if internal in OUTWARD.get(layer, set()):
        return True
    return layer != "tui" and (root == "espresso" or internal == "tui")


def violations(path: Path, source: str) -> tuple[str, ...]:
    """Inspect one source relative to the Khufu package.

    Returns
    -------
    tuple[str, ...]
        Diagnostics in source order, including file, line and dependency.

    Examples
    --------
    >>> from pathlib import Path
    >>> violations(Path("domain/job.py"), "import logging as log")
    ('khufu/domain/job.py:1: domain imports logging',)
    """
    layer = path.parts[0] if len(path.parts) > 1 else "root"
    package = ".".join(("khufu", *path.parent.parts))
    tree = ast.parse(source, filename=f"khufu/{path}")
    imports = [
        node
        for node in ast.walk(tree)
        if isinstance(node, (ast.Import, ast.ImportFrom))
    ]
    return tuple(
        f"khufu/{path}:{node.lineno}: {layer} imports {target}"
        for node in sorted(imports, key=lambda item: item.lineno)
        for target in _targets(node, package)
        if _forbidden(layer, target)
    )
