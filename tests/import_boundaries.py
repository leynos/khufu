"""Check static Python imports without loading any application modules.

The domain may use its own subpackages but cannot depend on the surrounding
layers. Only the inspector can import terminal libraries or other inspector modules.
Application services and ports cannot import a Kubernetes client library.
"""

import ast
from importlib.util import resolve_name
from pathlib import Path

OUTWARD = {
    "application": {"adapters", "cli", "tui"},
    "ports": {"application", "adapters", "cli", "tui"},
    "adapters": {"application", "cli", "tui"},
    "cli": {"adapters", "tui"},
    "tui": {"adapters", "cli"},
    "schemas": {"application", "adapters", "cli", "tui"},
    "platform": {"application", "adapters", "cli", "tui"},
}
PROCESS_MODULES = {"asyncio", "concurrent.futures", "os", "pty", "posix"}
PROCESS_IMPORTS = {
    *(f"{name}.*" for name in PROCESS_MODULES),
    "concurrent.futures.process",
    "concurrent.futures.ProcessPoolExecutor",
    "pty.spawn",
    "pty.fork",
    *(
        f"{module}.{name}"
        for module in ("os", "posix")
        for name in (
            "fork",
            "forkpty",
            "popen",
            "system",
            "posix_spawn",
            "posix_spawnp",
        )
    ),
    *(
        f"{module}.{operation}{suffix}"
        for module in ("os", "posix")
        for operation in ("exec", "spawn")
        for suffix in ("l", "le", "lp", "lpe", "v", "ve", "vp", "vpe")
    ),
    "asyncio.subprocess",
    "asyncio.create_subprocess_shell",
    "asyncio.create_subprocess_exec",
}

TERMINAL_MODULES = frozenset({
    "curses",
    "espresso",
    "prompt_toolkit",
    "pty",
    "rich",
    "termios",
    "textual",
    "tty",
})
CLUSTER_CLIENTS = frozenset({"kubernetes", "kubernetes_asyncio"})
# Each library belongs to one layer. Every other layer reaches it through a port.
LIBRARY_OWNERS = dict.fromkeys(TERMINAL_MODULES, "tui") | dict.fromkeys(
    CLUSTER_CLIENTS, "adapters"
)
DOMAIN_EXCLUSIONS = frozenset({
    "cuprum",
    "cyclopts",
    "femtologging",
    "logging",
    "multiprocessing",
    "subprocess",
})


def _targets(node: ast.Import | ast.ImportFrom, package: str) -> tuple[str, ...]:
    """Resolve relative imports and preserve original names before aliasing.

    Returns
    -------
    tuple[str, ...]
        Each dependency, including submodules imported from the package root.
    """
    if isinstance(node, ast.Import):
        return tuple(alias.name for alias in node.names)
    base = resolve_name("." * node.level + (node.module or ""), package)
    if base == "khufu" or base in PROCESS_MODULES:
        return tuple(f"{base}.{alias.name}" for alias in node.names)
    return (base,)


def _forbidden(layer: str, target: str) -> bool:
    """Check complete components so that logging_helpers remains distinct.

    Returns
    -------
    bool
        Whether a dependency crosses the static boundary.
    """
    root, _, suffix = target.partition(".")
    internal = suffix.partition(".")[0] if root == "khufu" else ""
    owner = "tui" if internal == "tui" else LIBRARY_OWNERS.get(root, layer)
    if owner != layer:
        return True
    if layer == "domain":
        return (
            root in DOMAIN_EXCLUSIONS
            or target in PROCESS_IMPORTS
            or (root == "khufu" and internal != "domain")
        )
    return internal in OUTWARD.get(layer, set())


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
    filename = Path("khufu") / path
    tree = ast.parse(source, filename=str(filename))
    imports = [
        node
        for node in ast.walk(tree)
        if isinstance(node, (ast.Import, ast.ImportFrom))
    ]
    return tuple(
        f"{filename}:{node.lineno}: {layer} imports {target}"
        for node in sorted(imports, key=lambda item: item.lineno)
        for target in _targets(node, package)
        if _forbidden(layer, target)
    )


def scan(package: Path) -> tuple[str, ...]:
    """Collect all static boundary failures under a package root.

    Returns
    -------
    tuple[str, ...]
        Diagnostics ordered by source path and import location.

    Raises
    ------
    ValueError
        No Python sources were discovered.

    Examples
    --------
    >>> scan(Path("khufu"))
    ()
    """
    sources = sorted(package.rglob("*.py"))
    if not sources:
        msg = "No Python modules found under the package root"
        raise ValueError(msg)
    return tuple(
        problem
        for path in sources
        for problem in violations(
            path.relative_to(package), path.read_text(encoding="utf-8")
        )
    )
