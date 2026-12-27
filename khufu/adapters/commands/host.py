"""Decode only bounded public fields from the fixed host command catalogue."""

import asyncio
import contextlib
import io
import json
import os
import re
import typing as typ

import cuprum

from khufu.adapters.commands import probes

if typ.TYPE_CHECKING:
    from khufu.domain.preflight import Readings

_MAX_OUTPUT = 131072
_VERSION = r"v?([0-9]{1,5}\.[0-9]{1,5}\.[0-9]{1,5})(?:[+ -]|$)"
_PREFIX = {"kind": "kind ", "kubectl": "Client Version: ", "helm": "", "podman": ""}


class _Capture(io.StringIO):
    """Continue draining a verbose tool while capping retained text."""

    def write(self, text: str, /) -> int:
        """Keep a single extra character to detect overflow.

        Returns
        -------
        int
            Accepted input length including discarded characters.
        """
        remaining = _MAX_OUTPUT + 1 - self.tell()
        super().write(text[:remaining])
        return len(text)


def _version(program: str, text: str) -> Readings:
    """Parse only a numeric release, excluding vendor suffixes.

    Returns
    -------
    Readings
        A version observation or no evidence.
    """
    if program == "podman":
        text = json.loads(text)["Client"]["Version"]
    match = re.match(_PREFIX[program] + _VERSION, text.strip().partition("\n")[0])
    return {program.upper() + "_VERSION": match[1]} if match else {}


def _info(text: str) -> Readings:
    """Discard paths and arbitrary strings from the engine document.

    Returns
    -------
    Readings
        Recognized fixed engine state only.
    """
    data = json.loads(text)
    host = data.get("host", {})
    observations: Readings = {}
    if host.get("serviceIsRemote") is True:
        return {"PODMAN_LOCAL": False}
    rootless = host.get("security", {}).get("rootless")
    if isinstance(rootless, bool):
        observations["PODMAN_ROOTLESS"] = rootless
    if isinstance(host.get("cgroupManager"), str):
        observations["PODMAN_CGROUP"] = host["cgroupManager"] == "systemd"
    if isinstance(data.get("store", {}).get("graphDriverName"), str):
        observations["STORAGE"] = data["store"]["graphDriverName"] == "overlay"
    if host.get("logDriver") in {"journald", "k8s-file", "json-file"}:
        observations["LOG_DRIVER"] = host["logDriver"]
    return observations


def _session(text: str) -> Readings:
    """Select known user properties without copying untrusted property text.

    Returns
    -------
    Readings
        Available logout guarantees.
    """
    fields = dict(line.split("=", 1) for line in text.splitlines() if "=" in line)
    result: Readings = {}
    if fields.get("Linger") in {"yes", "no"}:
        result["LINGERING"] = fields["Linger"] == "yes"
    delay = fields.get("UserStopDelayUSec", "")
    if re.fullmatch(r"infinity|[0-9]{1,16}(?:us|ms|s|min)?", delay):
        result["STOP_DELAY"] = delay
    return result


def _parse(command: cuprum.SafeCmd, text: str) -> Readings:
    """Decode a catalogue response without reflecting raw process text.

    Returns
    -------
    Readings
        Safe host evidence.
    """
    match command.argv[0]:
        case "info":
            return _info(text)
        case "show-user":
            return _session(text)
        case "--user":
            if text.strip() in {"SystemState=running", "SystemState=degraded"}:
                return {"USER_MANAGER": True}
            return {}
        case _:
            return _version(command.program, text)


async def _observe(command: cuprum.SafeCmd) -> Readings:
    """Quarantine both child streams and bound the observation deadline.

    Returns
    -------
    Readings
        Empty on a failed or unreadable probe.
    """
    captured = _Capture()
    context = cuprum.ExecutionContext(
        env={"KUBECONFIG": "/dev/null", "LC_ALL": "C", "SYSTEMD_PAGER": "cat"},
        stdout_sink=captured,
        stderr_sink=_Capture(),
    )
    with contextlib.suppress(
        OSError, ValueError, TypeError, KeyError, AttributeError, RecursionError
    ):
        async with asyncio.timeout(5):
            result = await command.run(context=context, capture=False, echo=True)
        if result.exit_code == 0 and captured.tell() <= _MAX_OUTPUT:
            return _parse(command, captured.getvalue())
    return {}


async def query(commands: tuple[cuprum.SafeCmd, ...]) -> Readings:
    """Execute only host-only vectors reconstructed from the catalogue.

    Returns
    -------
    Readings
        Independent observations, even after a missing tool.

    Raises
    ------
    ValueError
        If any vector is outside the doctor catalogue.
    """
    allowed = {c.argv_with_program: c for c in probes(os.geteuid())}
    keys = [c.argv_with_program for c in commands]
    if not set(keys).issubset(allowed):
        msg = "Unexpected doctor command"
        raise ValueError(msg)
    readings: Readings = {}
    for key in keys:
        readings.update(await _observe(allowed[key]))
    return readings
