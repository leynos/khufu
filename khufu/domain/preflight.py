"""Evaluate typed host evidence without inspecting a process or filesystem.

Guide adapter probe admission and application.doctor diagnosis.
"""

import dataclasses as dc
import enum

type Readings = dict[str, str | int | None]


@dc.dataclass(frozen=True, slots=True)
class Finding:
    """A public check result and its operator action."""

    code: str
    status: str
    observed: str
    supported: str
    remedy: str


_RULES = {
    "PLATFORM": ("Linux", "Run on Linux."),
    "ROOTLESS_USER": ("non-root UID", "Use an unprivileged account."),
    "SUBUID": (
        "valid subordinate UIDs",
        "Ask the administrator to allocate subordinate UIDs.",
    ),
    "SUBGID": (
        "valid subordinate GIDs",
        "Ask the administrator to allocate subordinate GIDs.",
    ),
    "PODMAN_STORE": (
        "verified active store",
        "Check the local rootless store and pause process.",
    ),
    "PODMAN_LOCAL": (
        "local engine",
        "Select local Podman without remote connection settings.",
    ),
    "PODMAN_ROOTLESS": ("rootless", "Use an initialized rootless Podman store."),
    "PODMAN_CGROUP": ("systemd", "Select the systemd cgroup manager."),
    "STORAGE": (
        "local overlay storage",
        "Check rootless overlay support on local storage.",
    ),
    "LOG_DRIVER": (
        "kind-readable logs",
        "If kind misses startup logs, use k8s-file for this invocation.",
    ),
    "CGROUP_V2": ("unified cgroup v2", "Use a unified cgroup v2 host."),
    "DELEGATION": ("delegated user subtree", "Ask for user service delegation."),
    "DELEGATED_CONTROLLERS": (
        "cpu memory pids",
        "Enable the required delegated controllers.",
    ),
    "USER_MANAGER_RUNNING": ("running user manager", "Start a user login session."),
    "USER_MANAGER": (
        "reachable user manager",
        "Use a login session with its own user bus.",
    ),
    "LINGERING": (
        "enabled for logout survival",
        "Keep a session open or ask about lingering.",
    ),
    "STOP_DELAY": (
        "effective user stop delay",
        "Review UserStopDelaySec with the administrator.",
    ),
    "OOMD": (
        "known memory pressure policy",
        "Review the user slice memory pressure policy.",
    ),
    "REBOOT": ("no reboot survival", "Reconcile interrupted jobs after reboot."),
    "PID_CAPACITY": (
        "available process IDs",
        "Check kernel and user cgroup process limits.",
    ),
    "IP_FORWARD": ("IPv4 forwarding", "Review kernel forwarding policy for kind."),
    **{
        key: (
            "built-in or loaded",
            f"Ask the administrator to verify {key.lower()} support.",
        )
        for key in ("IP_TABLES", "IP6_TABLES", "IPTABLE_NAT", "IP6TABLE_NAT")
    },
    "NETWORK": ("active local route", "Check network interfaces and routing."),
}
_TOOLS = ("PODMAN", "KIND", "KUBECTL", "HELM")
for _tool in _TOOLS:
    _RULES[_tool] = ("executable", f"Install {_tool.lower()} on PATH.")
    _RULES[_tool + "_VERSION"] = (
        "platform lock",
        f"Compare {_tool.lower()} with the qualified lock.",
    )
for _directory in ("RUNTIME", "STATE", "CACHE"):
    _RULES["XDG_" + _directory] = (
        "owned writable directory",
        f"Check XDG {_directory.lower()} permissions.",
    )
    _RULES["DISK_" + _directory] = (
        "free bytes",
        f"Check {_directory.lower()} filesystem space.",
    )
for _limit in ("MAX_USER_INSTANCES", "MAX_USER_WATCHES", "MAX_QUEUED_EVENTS"):
    _RULES["INOTIFY_" + _limit] = (
        "available events or watches",
        f"Check fs.inotify.{_limit.lower()}.",
    )

_ADVISORY = {"LINGERING", "STOP_DELAY", "OOMD", "REBOOT"}
_CODES = {"ROOTLESS_USER": "ROOTFUL_USER", "LINGERING": "LINGERING_DISABLED"}


def _classify(name: str, value: str | int | None) -> tuple[str, str]:
    """Distinguish unavailable, observed and qualified values.

    Returns
    -------
    tuple[str, str]
        Stable code and severity.
    """
    severity = "warning" if name in _ADVISORY else "failed"
    match value:
        case None:
            return name + "_UNAVAILABLE", severity
        case True:
            return name + "_OK", "passed"
        case False:
            suffix = "_MISSING" if name in _TOOLS else "_UNSUPPORTED"
            return _CODES.get(name, name + suffix), severity
        case int() if value <= 0:
            return name + "_INSUFFICIENT", severity
        case "unloaded" | "missing" | "unsafe" | "not_writable" | "invalid":
            return f"{name}_{str(value).upper()}", severity
        case _:
            return name + "_OBSERVED", "warning"


def _host_status(name: str, value: str | int | None) -> tuple[str, str]:
    """Apply the driver and packet-filter evidence before generic classification.

    Returns
    -------
    tuple[str, str]
        For example, journal tailing is an advisory risk.
    """
    if name == "LOG_DRIVER" and value == "journald":
        return "LOG_DRIVER_TAIL_RISK", "warning"
    if name == "LOG_DRIVER" and value in {"k8s-file", "json-file"}:
        return name + "_OK", "passed"
    if name in {"IP_TABLES", "IP6_TABLES", "IPTABLE_NAT", "IP6TABLE_NAT"} and value in {
        "loaded",
        "built-in",
    }:
        return name + "_OK", "passed"
    return _classify(name, value)


def assess(readings: Readings) -> tuple[Finding, ...]:
    """Report each prerequisite even if other probes failed.

    Returns
    -------
    tuple[Finding, ...]
        Fixed order, for example missing Linux evidence yields PLATFORM_UNAVAILABLE.
    """
    results = []
    for name, (supported, remedy) in _RULES.items():
        value = readings.get(name)
        code, status = _host_status(name, value)
        observed = "unavailable" if value is None else str(value)
        results.append(Finding(code, status, observed, supported, remedy))
    return tuple(results)


class Unmet(enum.StrEnum):
    """Stable classifications for invalid filesystem and mapping observations."""

    MISSING = "missing"
    UNSAFE = "unsafe"
    NOT_WRITABLE = "not_writable"
    INVALID = "invalid"


@dc.dataclass(frozen=True, slots=True)
class Evidence:
    """Linux readings and process admission facts for one doctor invocation."""

    uid: int
    readings: Readings
    session: set[str]
    active_store: bool | None
    available: set[str]


def permitted(source: Evidence) -> set[str]:
    """Admit only qualified commands with no implicit service activation.

    Returns
    -------
    set[str]
        Only the verified existing store permits the client version flag.
    """
    allowed = {"kind", "kubectl", "helm"}
    if source.readings.get("XDG_RUNTIME") is True:
        allowed.update(source.session & {"systemctl", "busctl"})
        if all((
            source.uid,
            source.active_store,
            source.readings.get("PODMAN_LOCAL") is True,
            source.readings.get("STORAGE") is True,
        )):
            allowed.add("podman")
    return allowed & source.available


def controllers(names: str) -> bool:
    """Check user delegation without depending on kernel display order.

    Returns
    -------
    bool
        True when CPU, memory and process limits are delegated.
    """
    return {"cpu", "memory", "pids"} <= set(names.split())


def storage(driver: object, backing: object) -> bool | None:
    """Qualify the observed engine storage without exposing path details.

    Returns
    -------
    bool | None
        None when an essential observation is missing.
    """
    if not isinstance(driver, str):
        return None
    if driver != "overlay":
        return False
    if not isinstance(backing, str):
        return None
    return backing in {"xfs", "extfs", "ext4", "btrfs"}


def log_driver(value: object) -> str | bool | None:
    """Retain recognized driver names and discard unknown input.

    Returns
    -------
    str | bool | None
        False denotes observed but unsupported logging.
    """
    if not isinstance(value, str):
        return None
    return value if value in {"journald", "k8s-file", "json-file"} else False


def systemd_manager(setting: object, cgroup: str) -> bool | None:
    """Require evidence of the actual Podman pause service manager.

    Returns
    -------
    bool | None
        An absent setting alone cannot establish systemd support.
    """
    if setting is not None and setting != "systemd":
        return False
    scope = cgroup.rsplit("/", 1)[-1]
    if scope.startswith("podman-pause-") and scope.endswith(".scope"):
        return True
    return None


# Doctor can report raw observations as warnings. A mutation requires
# positive evidence for the Boolean predicates supplied by host inspection.
_REQUIRED = (
    "PLATFORM",
    "ROOTLESS_USER",
    "SUBUID",
    "SUBGID",
    "PODMAN_LOCAL",
    "PODMAN_STORE",
    "PODMAN_ROOTLESS",
    "PODMAN_CGROUP",
    "STORAGE",
    "CGROUP_V2",
    "DELEGATION",
    "DELEGATED_CONTROLLERS",
    "USER_MANAGER_RUNNING",
    "USER_MANAGER",
    "IP_FORWARD",
    "NETWORK",
    "PODMAN",
    "KIND",
    "KUBECTL",
    "HELM",
    "XDG_RUNTIME",
    "XDG_STATE",
    "XDG_CACHE",
)


def unconfirmed(readings: Readings) -> str | None:
    """Identify a missing positive condition before a mutation.

    Returns
    -------
    str | None
        For example, unknown forwarding returns IP_FORWARD.
    """
    return next((key for key in _REQUIRED if readings.get(key) is not True), None)
