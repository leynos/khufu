"""Support source and installed discovery checks with independent evidence.

The application discovery and installed context tests compare fixture contents
before and after commands, excluding access times. Their expected public facts
come from pinned consumer declarations. Run this file in the installed
interpreter to detect checkout access, hook execution and network effects.
"""

import os
import typing as typ
from pathlib import Path, PurePosixPath

if typ.TYPE_CHECKING:
    import pytest

# The CLI never returns this status, so it always means a forbidden effect.
VIOLATION = 97


def checkout_state(root: Path) -> dict[Path, bytes | None]:
    """Record entries and contents without access times.

    Returns
    -------
    dict[Path,bytes|None]
        Files and directories under the fixture.
    """
    return {p: p.read_bytes() if p.is_file() else None for p in root.rglob("*")}


def use_local_workspace(patch: pytest.MonkeyPatch, root: Path) -> Path:
    """Isolate local discovery from host configuration and workspace selection.

    Returns
    -------
    Path
        The implicit workspace location, initially absent.
    """
    for variable in ("KHUFU_WORKSPACE", "PYTHONPATH"):
        patch.delenv(variable, raising=False)
    patch.setenv("XDG_CONFIG_HOME", str(root / "config"))
    patch.chdir(root)
    return root / "khufu.workspace.toml"


def expected_contract(name: str) -> dict[str, object]:
    """Describe the two pinned fixtures independently of the CLI projection.

    Returns
    -------
    dict[str, object]
        The complete public wire fields for Episodic or Ghillie.
    """
    first = name == "episodic"
    variable = "DATABASE_URL" if first else "GHILLIE_DATABASE_URL"
    return {
        "application": name,
        "schema_version": 1,
        "postgres": True,
        "cache": False,
        "chart_binding": "existingSecretName"
        if first
        else "secrets.existingSecretName",
        "image_bindings": {
            "repository": "image.repository",
            "tag": "image.tag",
            "pull_policy": "image.pullPolicy",
        },
        "ingress_bindings": None,
        "services": {variable: "postgres"},
        "variables": [variable],
        "codecs": {variable: "postgresql-asyncpg-uri"},
        "migrations": ["alembic-upgrade"] if first else [],
        "fixtures": [],
        "functional": [
            "series-profile-create-read" if first else "deterministic-report"
        ],
        "health": {
            "live": "/health/live" if first else "/health",
            "ready": "/health/ready" if first else "/ready",
        },
        "postgres_requirements": {
            "database": name,
            "owner": name,
            "instances": 1,
            "storage": "1Gi",
        },
        "cache_requirements": None,
        "persistence_required": False,
        "writable_mounts": int(first),
        "writable_paths": [str(PurePosixPath("/", "tmp"))] if first else [],
    }


def guard(event: str, args: tuple[typ.Any, ...], sibling: Path | None) -> None:
    """Refuse one forbidden effect, resolving relative paths first.

    Raises
    ------
    AssertionError
        A checkout hook, network operation or unrelated file was accessed.
    """
    network = {"socket.connect", "socket.getaddrinfo"}
    if event in network or event in {"subprocess.Popen", "os.system"}:
        msg = "Unexpected discovery effect"
        raise AssertionError(msg)
    if event != "open" or not sibling:
        return
    # Opening an existing descriptor reports an integer, which names no path.
    path = args[0]
    if not isinstance(path, str | bytes | os.PathLike):
        return
    if Path(os.fsdecode(path)).resolve().is_relative_to(sibling):
        msg = "Unrelated checkout opened"
        raise AssertionError(msg)


if __name__ == "__main__":
    import sys

    from khufu import console

    if not Path(console.__file__).is_relative_to(sys.prefix):
        sys.exit(99)
    names = ("episodic", "ghillie")
    sys.path.extend(str(Path.cwd() / name) for name in names)
    forbidden = None
    if sys.argv[1:3] == ["app", "get"]:
        forbidden = Path(next(n for n in names if n != sys.argv[3])).resolve()
    violations: list[str] = []

    def audit(event: str, args: tuple[object, ...]) -> None:
        """Record a violation so that a caught exception cannot hide it.

        Raises
        ------
        AssertionError
            The guard refused the effect.
        """
        try:
            guard(event, args, forbidden)
        except AssertionError:
            violations.append(event)
            raise

    sys.addaudithook(audit)
    status = console.main()
    sys.exit(VIOLATION if violations else status)
