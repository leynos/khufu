"""Collect host evidence without creating a runtime or activating a manager.

Combine host_engine and host_session with commands.probes for application.doctor.
"""

import asyncio
import os
import shutil
import stat
import tomllib
import typing as typ
from pathlib import Path

from khufu.adapters import host_engine, host_session
from khufu.adapters.commands import probes
from khufu.adapters.commands.host import query
from khufu.adapters.host_files import local, read
from khufu.adapters.host_metadata import marker
from khufu.adapters.host_storage import active_store, present
from khufu.domain.preflight import Evidence, permitted

if typ.TYPE_CHECKING:
    import collections.abc as cabc

    from khufu.domain.preflight import Readings


def _local_config(path: Path) -> bool | None:
    """Fail closed on remote settings, config modules or unknown configuration.

    Returns
    -------
    bool
        True for an absent file or an inspectable local engine configuration.
    """
    if not present(path):
        return True
    content = read(path)
    if content is None:
        return None
    data = tomllib.loads(content)
    engine = data.get("engine", {})
    if any((engine.get("env"), engine.get("tmp_dir"))):
        return None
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
    directories = (
        "containers.conf.d",
        "containers.rootless.d",
        "containers.rootless.conf.d",
    )
    if any(present(root / d) for d in directories):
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
    if not env.keys().isdisjoint(overrides):
        return False
    config = Path(env.get("XDG_CONFIG_HOME", home / ".config")) / "containers"
    try:
        if present(config / "podman-connections.json"):
            return None
        for root in (*roots, config):
            decision = _root_settings(root)
            if decision is not True:
                return decision
    except OSError, ValueError, AttributeError:
        return None
    return True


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
    result["USER_MANAGER_RUNNING"] = marker(
        Path(f"/run/user/{uid}/systemd/private"), stat.S_IFSOCK
    )
    result["PODMAN_LOCAL"] = local_engine(home, env, _ROOTS)
    session: set[str] = set()
    active = None
    if result["XDG_RUNTIME"] is True:
        session = host_session.existing_session(uid, runtime, env)
        active = active_store(home, runtime, uid, env)
    if uid and result["PODMAN_LOCAL"] is True:
        verified = runtime if active is True else None
        result.update(host_engine.observe(home, verified, env, _ROOTS))
    available = _available(uid, env, result)
    return Evidence(uid, result, session, active, available)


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
    return (
        source.readings
        | await query(selected, uid=source.uid)
        | {"PODMAN_STORE": source.active_store}
    )
