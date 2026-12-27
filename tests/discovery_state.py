"""Compare checkout contents without treating atime changes as writes."""

import typing as typ

if typ.TYPE_CHECKING:
    from pathlib import Path

    import pytest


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


def guard(event: str, args: tuple[object, ...], sibling: str) -> None:
    """Stop forbidden effects even if a command catches an ordinary exception.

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
    if str(args[0]).startswith(sibling):
        msg = "Unrelated checkout opened"
        raise AssertionError(msg)


if __name__ == "__main__":
    import sys
    from pathlib import Path

    from khufu import console

    if not Path(console.__file__).is_relative_to(sys.prefix):
        sys.exit(99)
    names = ("episodic", "ghillie")
    sys.path.extend(str(Path.cwd() / name) for name in names)
    forbidden = ""
    if sys.argv[1:3] == ["app", "get"]:
        forbidden = str(Path.cwd() / next(n for n in names if n != sys.argv[3])) + "/"
    sys.addaudithook(lambda event, args: guard(event, args, forbidden))
    sys.exit(console.main())
