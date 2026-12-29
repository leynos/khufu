"""Observe rootless storage and pause-process identity without joining namespaces.

Use host_files and host_metadata to gate Podman probes for doctor.
"""

import dataclasses as dc
import stat
import tomllib
import typing as typ
from pathlib import Path

from khufu.adapters.host_files import read
from khufu.adapters.host_metadata import directory, marker

if typ.TYPE_CHECKING:
    import collections.abc as cabc


_ROOTS = (Path("/usr/share/containers"), Path("/etc/containers"))


def user_config(home: Path, env: cabc.Mapping[str, str]) -> Path:
    """Resolve the Podman directory, treating an empty XDG selector as unset.

    Returns
    -------
    Path
        For example, an empty selector gives ``home/.config/containers``.
    """
    return Path(env.get("XDG_CONFIG_HOME") or home / ".config") / "containers"


def present(path: Path) -> bool:
    """Distinguish missing configuration from a failed metadata read.

    Returns
    -------
    bool
        True even for symlinks, including dangling links.
    """
    try:
        path.lstat()
    except FileNotFoundError:
        return False
    return True


def _standard_paths(path: Path) -> bool:
    """Check vendor configuration for relocated or additional stores.

    Returns
    -------
    bool
        True only for default overlay paths without alternate stores.
    """
    storage = tomllib.loads(read(path) or "")["storage"]
    expected = {
        "driver": "overlay",
        "graphroot": "/var/lib/containers/storage",
        "runroot": "/run/containers/storage",
    }
    if any(storage.get(k, v) != v for k, v in expected.items()):
        return False
    options = storage.get("options", {})
    return not any((
        storage.get("rootless_storage_path"),
        storage.get("imagestore"),
        storage.get("transient_store"),
        options.get("additionalimagestores"),
    ))


_STORE_SELECTORS = frozenset({
    "CONTAINERS_STORAGE_CONF",
    "STORAGE_DRIVER",
    "STORAGE_OPTS",
    "_CONTAINERS_ROOTLESS_UID",
})


def default_storage(
    home: Path, env: cabc.Mapping[str, str], roots: tuple[Path, ...] = _ROOTS
) -> bool | None:
    """Admit only the default rootless store layout.

    Returns
    -------
    bool | None
        False for an override and None for unavailable evidence.
    """
    if _STORE_SELECTORS.intersection(env):
        return False
    user = user_config(home, env) / "storage.conf"
    try:
        dropins = (root / "storage.conf.d" for root in (*roots, user.parent))
        if any(map(present, (user, *dropins))):
            return False
        return all(
            _standard_paths(p) for root in roots if present(p := root / "storage.conf")
        )
    except OSError, ValueError, KeyError, AttributeError, TypeError:
        return None


def _same_process(proc: Path, uid: int, executable: Path) -> bool:
    """Check process ownership and executable inode before reading arguments.

    Returns
    -------
    bool
        True for the invoking user's expected binary.
    """
    return proc.stat().st_uid == uid and (proc / "exe").samefile(executable)


def pause_identity(proc: Path, uid: int, executable: Path) -> bool:
    """Match the observed rootless pause command and namespace mapping.

    Returns
    -------
    bool
        False for a recycled PID pointing at an unrelated same-user process.
    """
    if not _same_process(proc, uid, executable):
        return False
    mapping = (read(proc / "uid_map") or "").split()
    if mapping[:3] != ["0", str(uid), "1"]:
        return False
    return read(proc / "cmdline") == "catatonit\0-P\0"


def _store_path(home: Path, env: cabc.Mapping[str, str]) -> Path | None:
    """Resolve the default data root without following a redirected store.

    Returns
    -------
    Path | None
        Relative roots are ambiguous and cannot support admission.
    """
    if not all((home.is_absolute(), default_storage(home, env))):
        return None
    store = Path(env.get("XDG_DATA_HOME", home / ".local/share")) / "containers/storage"
    if not store.is_absolute() or store.resolve() != store:
        return None
    return store


@dc.dataclass(frozen=True, slots=True)
class PausePaths:
    """Linux process metadata and trusted executable for an observed store."""

    processes: Path = Path("/proc")
    executable: Path = Path("/usr/libexec/catatonit/catatonit")


def active_store(
    home: Path, runtime: Path, uid: int, env: cabc.Mapping[str, str]
) -> bool | None:
    """Avoid initializing a store or starting the rootless pause process.

    Returns
    -------
    bool
        True for an active default rootless store.
    """
    try:
        store = _store_path(home, env)
    except OSError:
        return None
    if store is None:
        return None
    return store_state(store, runtime, uid, PausePaths())


def store_state(store: Path, runtime: Path, uid: int, paths: PausePaths) -> bool | None:
    """Observe the selected store and verify the referenced process.

    Returns
    -------
    bool | None
        A vanished process yields unknown evidence, a wrong executable false.
    """
    root = runtime / "libpod"
    status = directory(root, uid, private=True)
    if status is not True:
        return None if status is None else False
    state = root / "tmp"
    required = (
        marker(state / "alive", stat.S_IFREG),
        marker(state / "pause.pid", stat.S_IFREG),
        marker(store / "db.sql", stat.S_IFREG),
        marker(runtime / "containers", stat.S_IFDIR),
    )
    if not all(required):
        return None if None in required else False
    pid = read(state / "pause.pid")
    if pid is None or not pid.isdecimal():
        return None
    try:
        return pause_identity(paths.processes / pid, uid, paths.executable)
    except OSError:
        return None
