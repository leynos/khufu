"""Observe active rootless Podman metadata without opening the engine.

Treat incomplete or changing information as unavailable. Only the version flag
can be launched after the configuration, process and store checks succeed.

Supply doctor with preflight readings from host_files and host_storage.
"""

import os
import sqlite3
import tomllib
import typing as typ
from pathlib import Path

from khufu.adapters.host_files import read
from khufu.adapters.host_metadata import podman_root
from khufu.adapters.host_storage import present
from khufu.domain import preflight

if typ.TYPE_CHECKING:
    import collections.abc as cabc


def _snapshot(database: Path) -> tuple[int, ...] | None:
    """Check that the database has no journal requiring recovery.

    Returns
    -------
    tuple[int, ...] | None
        None when an immutable read cannot be trusted.
    """
    if any(
        present(database.with_name(database.name + s))
        for s in ("-wal", "-journal", "-shm")
    ):
        return None
    if database.resolve() != database:
        return None
    # The immutable read can advance access time even on a quiescent store.
    info = database.stat()
    return (
        info.st_dev,
        info.st_ino,
        info.st_mode,
        info.st_nlink,
        info.st_uid,
        info.st_gid,
        info.st_size,
        info.st_mtime_ns,
        info.st_ctime_ns,
    )


def graph_driver(store: Path) -> str | None:
    """Read only the stable graph configuration from a quiescent store.

    Returns
    -------
    str | None
        None when the database changes or belongs to a different root.
    """
    database = store / "db.sql"
    before = _snapshot(database)
    if before is None:
        return None
    connection = sqlite3.connect(database.as_uri() + "?mode=ro&immutable=1", uri=True)
    try:
        connection.execute("PRAGMA trusted_schema = OFF")
        row = connection.execute(
            "SELECT GraphDriver FROM DBConfig WHERE SchemaVersion=1 "
            "AND GraphRoot=? LIMIT 1",
            (str(store),),
        ).fetchone()
    finally:
        connection.close()
    if not row or _snapshot(database) != before:
        return None
    return row[0]


def backing(store: Path, mounts: str) -> str | None:
    """Match the store device to the current process's kernel mount table.

    Returns
    -------
    str | None
        An unambiguous filesystem type such as ext4.
    """
    device = store.stat().st_dev
    pair = f"{os.major(device)}:{os.minor(device)}"
    types = {
        line.partition(" - ")[2].split()[0]
        for line in mounts.splitlines()
        if line.split()[2:3] == [pair] and " - " in line
    }
    return types.pop() if len(types) == 1 else None


def _configuration(roots: tuple[Path, ...]) -> cabc.Iterator[Path]:
    """Visit vendor, system, system rootless and user settings in order.

    Yields
    ------
    Path
        Candidate files, with the system root immediately before the user root.

    Raises
    ------
    ValueError
        For a rootless override outside the documented system location.
    """
    for index, root in enumerate(roots):
        yield root / "containers.conf"
        override = root / "containers.rootless.conf"
        if index == len(roots) - 2:
            yield override
        elif present(override):
            message = "ambiguous rootless configuration"
            raise ValueError(message)


def settings(roots: tuple[Path, ...]) -> tuple[object, object]:
    """Resolve explicit containers.conf settings in system to user order.

    Returns
    -------
    tuple[object,object]
        Absent logging and cgroup settings remain unknown.

    Raises
    ------
    ValueError
        For ambiguous or unreadable configuration.
    """
    logging = manager = None
    for path in _configuration(roots):
        if present(path):
            content = read(path)
            if content is None:
                message = "unreadable configuration"
                raise ValueError(message)
            data = tomllib.loads(content)
            logging = data.get("containers", {}).get("log_driver", logging)
            manager = data.get("engine", {}).get("cgroup_manager", manager)
    return logging, manager


def _storage(store: Path) -> bool | None:
    """Qualify the graph driver independently of the pause process.

    Returns
    -------
    bool | None
        Unavailable if the driver cannot be inspected.
    """
    try:
        driver = graph_driver(store)
    except OSError, ValueError, sqlite3.Error:
        return None
    try:
        fs = backing(store, read(Path("/proc/self/mountinfo")) or "")
    except OSError, IndexError:
        fs = None
    return preflight.storage(driver, fs)


def _configured(roots: tuple[Path, ...], pid: str) -> preflight.Readings:
    """Apply explicit settings even when a pause scope cannot be read.

    Returns
    -------
    Readings
        Unreadable settings prevent conclusions about either configured value.
    """
    try:
        logging, manager = settings(roots)
    except OSError, ValueError, AttributeError:
        return {}
    result: preflight.Readings = {"LOG_DRIVER": preflight.log_driver(logging)}
    if pid.isdecimal():
        group = read(Path("/proc") / pid / "cgroup") or ""
        result["PODMAN_CGROUP"] = preflight.systemd_manager(manager, group)
    return result


def _pause_pid(runtime: Path) -> str:
    """Read the verified runtime's pause process identifier.

    Returns
    -------
    str
        Empty when the process metadata is unavailable.
    """
    return read(runtime / "libpod/tmp/pause.pid") or ""


def observe(
    home: Path,
    runtime: Path | None,
    env: cabc.Mapping[str, str],
    roots: tuple[Path, ...],
) -> preflight.Readings:
    """Read local settings and restrict store access to a verified runtime.

    Returns
    -------
    Readings
        A verified pause scope witnesses systemd use without guessing defaults.
    """
    user = podman_root(home, env, kind="config")
    if user is None:
        return {}
    store = podman_root(home, env, kind="store")
    if runtime is None or store is None:
        return _configured((*roots, user), "")
    result: preflight.Readings = {"STORAGE": _storage(store)}
    pid = _pause_pid(runtime)
    if pid.isdecimal():
        result["PODMAN_ROOTLESS"] = True
    return result | _configured((*roots, user), pid)
