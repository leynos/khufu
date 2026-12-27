"""Collect host evidence without creating a runtime or activating a manager."""

import asyncio
import contextlib
import os
import shutil
import tomllib
import typing as typ
from pathlib import Path

from khufu.adapters.commands import probes
from khufu.adapters.commands.host import query
from khufu.adapters.host_files import local, read

if typ.TYPE_CHECKING:
    from khufu.domain.preflight import Readings


def _local_config(path: Path) -> bool:
    """Fail closed on remote settings, config modules or unknown configuration.

    Returns
    -------
    bool
        True for an absent file or an inspectable local engine configuration.
    """
    if not path.exists():
        return True
    content = read(path)
    if content is None:
        return False
    data = tomllib.loads(content)
    engine = data.get("engine", {})
    return not any(
        engine.get(key) for key in ("remote", "active_service", "service_destinations")
    )


def local_engine(home: Path) -> bool:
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
    if any(os.environ.get(key) for key in overrides):
        return False
    config = Path(os.environ.get("XDG_CONFIG_HOME", home / ".config")) / "containers"
    roots = (Path("/usr/share/containers"), Path("/etc/containers"), config)
    with contextlib.suppress(OSError, ValueError, AttributeError):
        if (config / "podman-connections.json").exists():
            return False
        for root in roots:
            if not _local_config(root / "containers.conf"):
                return False
            if (root / "containers.conf.d").exists():
                return False
        return True
    return False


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


def _existing_session(uid: int, runtime: Path) -> set[str]:
    """Only address an existing local manager on the invoking user's bus.

    Returns
    -------
    set[str]
        Commands safe for this session.
    """
    allowed: set[str] = set()
    bus = runtime / "bus"
    if os.environ.get("DBUS_SESSION_BUS_ADDRESS") not in {None, f"unix:path={bus}"}:
        return allowed
    if runtime != Path(f"/run/user/{uid}") or not bus.is_socket():
        return allowed
    if (runtime / "systemd/private").is_socket():
        allowed.add("systemctl")
    if "DBUS_SYSTEM_BUS_ADDRESS" not in os.environ and _login_manager():
        allowed.add("loginctl")
    return allowed


def _active_store(home: Path, runtime: Path) -> bool:
    """Avoid initializing a store or starting the rootless pause process.

    Returns
    -------
    bool
        True for an active default rootless store.
    """
    store = (
        Path(os.environ.get("XDG_DATA_HOME", home / ".local/share"))
        / "containers/storage"
    )
    state = runtime / "libpod/tmp"
    pid = read(state / "pause.pid") or ""
    if not pid.isdecimal() or not (state / "alive").is_file():
        return False
    proc = Path("/proc") / pid
    with contextlib.suppress(OSError):
        return all((
            (store / "db.sql").is_file(),
            (runtime / "containers").is_dir(),
            proc.stat().st_uid == os.geteuid(),
        ))
    return False


def inspect_host() -> Readings:
    """Collect failing and independent observations in one read-only pass.

    Returns
    -------
    Readings
        Host facts for the pure policy evaluator.
    """
    uid = os.geteuid()
    home = Path(os.environ.get("HOME", ""))
    result = local(uid, home)
    runtime = Path(os.environ.get("XDG_RUNTIME_DIR", ""))
    result["USER_MANAGER_RUNNING"] = Path(
        f"/run/user/{uid}/systemd/private"
    ).is_socket()
    result["PODMAN_LOCAL"] = local_engine(home)
    allowed = {"kind", "kubectl", "helm"}
    if result["XDG_RUNTIME"] is True:
        allowed.update(_existing_session(uid, runtime))
        if all((uid, result["PODMAN_LOCAL"], _active_store(home, runtime))):
            allowed.add("podman")
    available = {
        name
        for name in (*allowed, "podman", "kind", "kubectl", "helm")
        if shutil.which(name)
    }
    for tool in ("podman", "kind", "kubectl", "helm"):
        result[tool.upper()] = tool in available
    selected = tuple(c for c in probes(uid) if c.program in allowed & available)
    return result | asyncio.run(query(selected))
