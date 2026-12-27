"""Collect host evidence without creating a runtime or activating a manager."""

import asyncio
import dataclasses as dc
import os
import shutil
import tomllib
import typing as typ
from pathlib import Path

from khufu.adapters.commands import probes
from khufu.adapters.commands.host import query
from khufu.adapters.host_files import local, read

if typ.TYPE_CHECKING:
    import collections.abc as cabc

    from khufu.domain.preflight import Readings


def _present(path: Path) -> bool:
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


def _local_config(path: Path) -> bool | None:
    """Fail closed on remote settings, config modules or unknown configuration.

    Returns
    -------
    bool
        True for an absent file or an inspectable local engine configuration.
    """
    if not _present(path):
        return True
    content = read(path)
    if content is None:
        return None
    data = tomllib.loads(content)
    engine = data.get("engine", {})
    return not any(
        engine.get(key) for key in ("remote", "active_service", "service_destinations")
    )


def _root_settings(root: Path) -> bool | None:
    """Refuse unreadable settings or unexamined system and per-UID overrides.

    Returns
    -------
    bool | None
        None if local execution is uncertain.
    """
    if any(_present(root / d) for d in ("containers.conf.d", "containers.rootless.d")):
        return None
    general = _local_config(root / "containers.conf")
    if general is not True:
        return general
    return _local_config(root / "containers.rootless.conf")


_ROOTS = (Path("/usr/share/containers"), Path("/etc/containers"))


def local_engine(
    home: Path, env: cabc.Mapping[str, str], roots: tuple[Path, ...] = _ROOTS
) -> bool | None:
    """Exclude remote or ambiguous effective Podman connections before launch.

    Returns
    -------
    bool
        True only when the default configuration is inspectable and local.
    """
    overrides = (
        "CONTAINER_HOST",
        "CONTAINER_CONNECTION",
        "CONTAINERS_CONF",
        "CONTAINERS_CONF_OVERRIDE",
        "PODMAN_CONNECTIONS_CONF",
        "CONTAINERS_CONF_MODULES",
    )
    if any(env.get(key) for key in overrides):
        return False
    config = Path(env.get("XDG_CONFIG_HOME", home / ".config")) / "containers"
    try:
        if _present(config / "podman-connections.json"):
            return None
        for root in (*roots, config):
            decision = _root_settings(root)
            if decision is not True:
                return decision
    except OSError, ValueError, AttributeError:
        return None
    return True


def _login_manager() -> bool:
    """Require an existing logind service process before asking loginctl.

    Returns
    -------
    bool
        True only if systemd-logind is already in its service cgroup.
    """
    path = Path("/sys/fs/cgroup/system.slice/systemd-logind.service/cgroup.procs")
    pids = (read(path) or "").split()
    return any(
        read(Path("/proc") / pid / "comm") == "systemd-logind"
        for pid in pids
        if pid.isdecimal()
    )


def _existing_session(uid: int, runtime: Path, env: cabc.Mapping[str, str]) -> set[str]:
    """Only address an existing local manager on the invoking user's bus.

    Returns
    -------
    set[str]
        Commands safe for this session.
    """
    allowed: set[str] = set()
    bus = runtime / "bus"
    if env.get("DBUS_SESSION_BUS_ADDRESS") not in {None, f"unix:path={bus}"}:
        return allowed
    if runtime != Path(f"/run/user/{uid}"):
        return allowed
    if not bus.is_socket():
        return allowed
    if (runtime / "systemd/private").is_socket():
        allowed.add("systemctl")
    if "DBUS_SYSTEM_BUS_ADDRESS" not in env and _login_manager():
        allowed.update(("loginctl", "busctl"))
    return allowed


def _active_store(
    home: Path, runtime: Path, uid: int, env: cabc.Mapping[str, str]
) -> bool | None:
    """Avoid initializing a store or starting the rootless pause process.

    Returns
    -------
    bool
        True for an active default rootless store.
    """
    store = Path(env.get("XDG_DATA_HOME", home / ".local/share")) / "containers/storage"
    state = runtime / "libpod/tmp"
    pid = read(state / "pause.pid") or ""
    if not pid.isdecimal() or not (state / "alive").is_file():
        return False
    proc = Path("/proc") / pid
    try:
        return all((
            (store / "db.sql").is_file(),
            (runtime / "containers").is_dir(),
            proc.stat().st_uid == uid,
        ))
    except OSError:
        return None


@dc.dataclass(frozen=True, slots=True)
class Evidence:
    """Linux readings and process admission facts for one doctor invocation."""

    uid: int
    readings: Readings
    session: set[str]
    active_store: bool | None
    available: set[str]


def _available(uid: int, env: cabc.Mapping[str, str], result: Readings) -> set[str]:
    """Record tool presence separately from admission to execute.

    Returns
    -------
    set[str]
        Executables found on the same search path as the caller.
    """
    available = {
        str(c.program)
        for c in probes(uid)
        if shutil.which(c.program, path=env.get("PATH", os.defpath))
    }
    for tool in ("podman", "kind", "kubectl", "helm"):
        result[tool.upper()] = tool in available
    return available


def collect(uid: int, env: cabc.Mapping[str, str]) -> Evidence:
    """Read metadata without invoking a tool or initializing a store.

    Returns
    -------
    Evidence
        For example, an isolated home supplies no session permissions.
    """
    home = Path(env.get("HOME", ""))
    result = local(uid, home, env)
    runtime = Path(env.get("XDG_RUNTIME_DIR", ""))
    result["USER_MANAGER_RUNNING"] = Path(
        f"/run/user/{uid}/systemd/private"
    ).is_socket()
    result["PODMAN_LOCAL"] = local_engine(home, env)
    session: set[str] = set()
    active = None
    if result["XDG_RUNTIME"] is True:
        session = _existing_session(uid, runtime, env)
        active = _active_store(home, runtime, uid, env)
    available = _available(uid, env, result)
    return Evidence(uid, result, session, active, available)


def permitted(source: Evidence) -> set[str]:
    """Restrict selection to existing sessions and unambiguous local engines.

    Returns
    -------
    set[str]
        For example, a remote connection excludes both Podman probes.
    """
    allowed = {"kind", "kubectl", "helm"}
    if source.readings["XDG_RUNTIME"] is True:
        allowed.update(source.session)
        if all((
            source.uid,
            source.readings["PODMAN_LOCAL"] is True,
            source.active_store,
        )):
            allowed.add("podman")
    return allowed & source.available


def inspect_host(source: Evidence) -> Readings:
    """Execute only the permitted subset of the fixed host catalogue.

    Returns
    -------
    Readings
        For example, a missing tool supplies no version.
    """
    return asyncio.run(inspect_async(source))


async def inspect_async(source: Evidence) -> Readings:
    """Share the exact admitted probe set with an existing worker event loop.

    Returns
    -------
    Readings
        For example, an unverified session still omits manager queries.
    """
    allowed = permitted(source)
    selected = tuple(c for c in probes(source.uid) if c.program in allowed)
    return source.readings | await query(selected)
