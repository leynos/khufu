"""Observe existing user and login sessions without connecting to a bus.

Use host_files to limit doctor queries to existing manager processes.
"""

import typing as typ
from pathlib import Path

from khufu.adapters.host_files import read

if typ.TYPE_CHECKING:
    import collections.abc as cabc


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


def existing_session(uid: int, runtime: Path, env: cabc.Mapping[str, str]) -> set[str]:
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
