"""Read bounded Linux metadata without probing write access by mutation."""

import contextlib
import os
import stat
import sys
import typing as typ
from pathlib import Path

from khufu.domain import preflight

if typ.TYPE_CHECKING:
    import collections.abc as cabc

    from khufu.domain.preflight import Readings

_MAX = 262144
_BASE = Path("/sys/fs/cgroup")
_LINGER = Path("/var/lib/systemd/linger")


def read(path: Path) -> str | None:
    """Read a small regular file, treating missing or unsafe evidence as absent.

    Returns
    -------
    str | None
        A complete text record, never a partial file.
    """
    with contextlib.suppress(OSError, UnicodeError):
        if path.is_file():
            with path.open(encoding="utf-8") as source:
                data = source.read(_MAX + 1)
            if len(data) <= _MAX:
                return data.strip()
    return None


def _counter(value: str | None) -> int | None:
    """Parse at most one unsigned 64-bit decimal counter.

    Returns
    -------
    int | None
        Counter or unavailable.
    """
    digits = value or ""
    if digits.isdecimal() and len(digits) <= len(str(2**64 - 1)):
        return int(digits)
    return None


def _valid_range(start: str, count: str) -> bool:
    """Check that the positive subordinate range fits Linux identifiers.

    Returns
    -------
    bool
        True if the range does not overflow.
    """
    low, size = _counter(start), _counter(count)
    if not low or not size:
        return False
    return low + size <= 2**32 - 1


def subordinate(data: str | None, owners: set[str]) -> str | bool | None:
    """Match numeric IDs and login names, excluding malformed or empty ranges.

    Returns
    -------
    str | bool | None
        Mapping evidence or the reason it could not be established.
    """
    if data is None:
        return None
    ranges = [
        line.partition(":")[2]
        for line in data.splitlines()
        if line.partition(":")[0] in owners
    ]
    if not ranges:
        return preflight.Unmet.MISSING
    for entry in ranges:
        start, _, count = entry.partition(":")
        if _valid_range(start, count):
            return True
    return preflight.Unmet.INVALID


def directory(path: Path, uid: int, *, private: bool) -> str | bool | None:
    """Reject symlinks, wrong ownership and group or public write access.

    Returns
    -------
    str | bool | None
        True for writable directories or a fixed failure reason.
    """
    if not path.is_absolute():
        return preflight.Unmet.MISSING
    with contextlib.suppress(OSError):
        if not path.exists():
            return preflight.Unmet.MISSING
        info = path.lstat()
        unsafe = 0o077 if private else 0o022
        if any((
            not stat.S_ISDIR(info.st_mode),
            info.st_uid != uid,
            info.st_mode & unsafe,
        )):
            return preflight.Unmet.UNSAFE
        return (
            True
            if os.access(path, os.W_OK | os.X_OK, effective_ids=True)
            else preflight.Unmet.NOT_WRITABLE
        )
    return None


def _space(path: Path) -> int | None:
    """Check available bytes for the invoking user without allocating space.

    Returns
    -------
    int | None
        Available bytes on this filesystem.
    """
    with contextlib.suppress(OSError):
        fs = os.statvfs(path)
        return fs.f_bavail * fs.f_frsize
    return None


def _xdg(uid: int, home: Path, env: cabc.Mapping[str, str]) -> Readings:
    """Check all XDG roots independently, without creating implicit defaults.

    Returns
    -------
    Readings
        Directory status and available bytes for each existing safe root.
    """
    result: Readings = {}
    paths = {
        "RUNTIME": Path(env.get("XDG_RUNTIME_DIR", "")),
        "STATE": Path(env.get("XDG_STATE_HOME", home / ".local/state")),
        "CACHE": Path(env.get("XDG_CACHE_HOME", home / ".cache")),
    }
    for key, path in paths.items():
        valid = directory(path, uid, private=key == "RUNTIME")
        result["XDG_" + key] = valid
        if valid is True:
            result["DISK_" + key] = _space(path)
    return result


def _remaining(current: Path, maximum: int) -> int | None:
    """Apply one ancestor's PID budget to the current upper bound.

    Returns
    -------
    int | None
        Free slots or unavailable.
    """
    limit = read(current / "pids.max")
    if limit == "max":
        return maximum
    allowed = _counter(limit)
    used = _counter(read(current / "pids.current"))
    if allowed is None or used is None:
        return None
    return min(maximum, max(allowed - used, 0))


def _hierarchy() -> Path | None:
    """Accept only a relative suffix inside the unified hierarchy.

    Returns
    -------
    Path | None
        The current process location beneath the cgroup mount.
    """
    location = read(Path("/proc/self/cgroup")) or ""
    if not location.startswith("0::/"):
        return None
    relative = Path(location[4:])
    if relative.is_absolute() or ".." in relative.parts:
        return None
    return relative


def _controller_levels(relative: Path) -> tuple[Path, ...] | None:
    """Locate constrained ancestors, including a namespaced hierarchy root.

    Returns
    -------
    tuple[Path, ...] | None
        A true root lacks pids.max. Other lookup failures mean unknown limits.
    """
    levels = []
    try:
        (_BASE / "pids.max").stat()
    except FileNotFoundError:
        pass
    except OSError:
        return None
    else:
        levels.append(_BASE)
    current = _BASE
    for component in relative.parts:
        current /= component
        levels.append(current)
    return tuple(levels)


def _capacity() -> int | None:
    """Calculate the smallest applicable process allowance, including ancestors.

    Returns
    -------
    int | None
        Remaining cgroup allowance capped by the kernel identifier limit.
    """
    maximum = _counter(read(Path("/proc/sys/kernel/pid_max")))
    relative = _hierarchy()
    if maximum is None or relative is None:
        return None
    levels = _controller_levels(relative)
    if levels is None:
        return None
    for current in levels:
        maximum = _remaining(current, maximum)
        if maximum is None:
            return None
    return maximum


def _cgroups(uid: int) -> Readings:
    """Examine delegation on the user manager rather than the observer's scope.

    Returns
    -------
    Readings
        Unified hierarchy, delegated controller and pressure policy observations.
    """
    mounts = read(Path("/proc/self/mountinfo"))
    result: Readings = {"PID_CAPACITY": _capacity()}
    if mounts:
        result["CGROUP_V2"] = any(
            " - cgroup2 " in line and " /sys/fs/cgroup " in line
            for line in mounts.splitlines()
        )
    user = _BASE / "user.slice" / f"user-{uid}.slice" / f"user@{uid}.service"
    controllers = read(user / "cgroup.controllers")
    if controllers is not None:
        result["DELEGATED_CONTROLLERS"] = preflight.controllers(controllers)
        result["DELEGATION"] = os.access(
            user / "cgroup.subtree_control", os.W_OK, effective_ids=True
        )
    return result


def _active_route(line: str) -> bool | None:
    """Check the UP and REJECT flags and live interface for a default route.

    Returns
    -------
    bool
        True for an active default route.
    """
    match line.split():
        case [interface, "00000000", _, flags_text, _, _, _, "00000000", *_]:
            if Path(interface).name != interface or interface == "..":
                return False
        case _:
            return False
    try:
        flags = int(flags_text, 16)
    except ValueError:
        return False
    if flags & 0x201 != 1:
        return False
    state = read(Path("/sys/class/net") / interface / "operstate")
    return None if state is None else state == "up"


def packet_filters(config: str, loaded: Path, modules: Path) -> Readings:
    """Inspect running kernel capabilities without requesting module loading.

    Returns
    -------
    Readings
        A module file establishes availability on disk only.
    """
    lines = set(config.splitlines())
    result: Readings = {}
    for module, option, family in (
        ("ip_tables", "IP_NF_IPTABLES", "ipv4"),
        ("ip6_tables", "IP6_NF_IPTABLES", "ipv6"),
        ("iptable_nat", "IP_NF_NAT", "ipv4"),
        ("ip6table_nat", "IP6_NF_NAT", "ipv6"),
    ):
        key = module.upper()
        folder = modules / "kernel/net" / family / "netfilter"
        result[key] = None
        if f"CONFIG_{option}=y" in lines:
            result[key] = "built-in"
        elif (loaded / module).is_dir():
            result[key] = "loaded"
        elif f"# CONFIG_{option} is not set" in lines:
            result[key] = "missing"
        elif f"CONFIG_{option}=m" in lines and any(folder.glob(f"{module}.ko*")):
            result[key] = "unloaded"
    return result


def _route_status(routes: str) -> bool | None:
    """Combine observed routes without losing unreadable candidates.

    Returns
    -------
    bool | None
        A usable route wins even if a different interface disappeared.
    """
    states = set(map(_active_route, routes.splitlines()[1:]))
    if True in states:
        return True
    return None if None in states else False


def _kernel() -> Readings:
    """Inspect local network and kernel limits without sending any traffic.

    Returns
    -------
    Readings
        Independent counters and network observations.
    """
    result: Readings = {}
    for key in ("max_user_instances", "max_user_watches", "max_queued_events"):
        result["INOTIFY_" + key.upper()] = _counter(
            read(Path("/proc/sys/fs/inotify") / key)
        )
    forwarding = _counter(read(Path("/proc/sys/net/ipv4/ip_forward")))
    if forwarding is not None:
        result["IP_FORWARD"] = forwarding == 1
    routes = read(Path("/proc/net/route"))
    if routes:
        result["NETWORK"] = _route_status(routes)
    release = os.uname().release
    config = read(Path("/boot") / f"config-{release}") or ""
    return result | packet_filters(
        config, Path("/sys/module"), Path("/lib/modules") / release
    )


def _accounts(uid: int) -> set[str]:
    """Collect matching local account names for subordinate ID and linger checks.

    Returns
    -------
    set[str]
        An empty set when no local account matches.
    """
    passwd = read(Path("/etc/passwd")) or ""
    records = (line.split(":") for line in passwd.splitlines())
    return {fields[0] for fields in records if fields[2:3] == [str(uid)]}


def _record_lingering(result: Readings, names: set[str]) -> None:
    """Record marker evidence only for a unique local account."""
    if len(names) == 1:
        marker = _LINGER / next(iter(names))
        with contextlib.suppress(OSError):
            try:
                mode = marker.stat(follow_symlinks=False).st_mode
            except FileNotFoundError:
                result["LINGERING"] = False
            else:
                result["LINGERING"] = True if stat.S_ISREG(mode) else None


def local(uid: int, home: Path, env: cabc.Mapping[str, str]) -> Readings:
    """Read identity, kernel and XDG facts without invoking a tool.

    Returns
    -------
    Readings
        Evidence including unavailable observations.
    """
    names = _accounts(uid)
    owners = {str(uid), *names}
    result: Readings = {
        "PLATFORM": sys.platform == "linux",
        "ROOTLESS_USER": uid != 0,
        "SUBUID": subordinate(read(Path("/etc/subuid")), owners),
        "SUBGID": subordinate(read(Path("/etc/subgid")), owners),
        "REBOOT": "interrupted",
    }
    _record_lingering(result, names)
    return result | _xdg(uid, home, env) | _cgroups(uid) | _kernel()
