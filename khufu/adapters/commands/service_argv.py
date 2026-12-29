"""Fixed unit and environment grammar shared by probe and service start."""

import os
import re
import sys
import typing as typ

if typ.TYPE_CHECKING:
    from pathlib import Path

    from khufu.domain.supervision import Attempt


FINALIZER_SECONDS = 10
_ENTRY: str = "khufu.worker"


def session_address() -> tuple[str, str]:
    """Derive the local user runtime, for example session_address().

    Returns
    -------
    tuple[str, str]
        The explicit runtime directory and local bus address.
    """
    runtime = f"/run/user/{os.getuid()}"
    return runtime, f"unix:path={runtime}/bus"


def worker_argv(directory: Path, attempt: Attempt) -> tuple[str, ...]:
    """Build the service and finalizer with a clean environment.

    Returns
    -------
    tuple[str, ...]
        Arguments shared by the controlled and real command paths.

    Raises
    ------
    ValueError
        If a path could change the systemd property grammar.
    """
    python = sys.executable
    if not all(
        re.fullmatch(r"/[A-Za-z0-9_./+-]+", path) for path in (python, str(directory))
    ):
        message = "unsupported worker path"
        raise ValueError(message)
    runtime, bus = session_address()
    clean = ("/usr/bin/env", "-i", "INVOCATION_ID=${INVOCATION_ID}")
    args = (str(directory), attempt.job.value.hex(), str(attempt.number))
    finalizer = (
        *clean,
        "SERVICE_RESULT=${SERVICE_RESULT}",
        "EXIT_STATUS=${EXIT_STATUS}",
        python,
        "-I",
        "-m",
        "khufu.worker",
        "finalize",
        *args,
    )
    return (
        "--user",
        "--service-type=exec",
        "--collect",
        "--json=short",
        f"--unit={unit_name(attempt)}",
        f"--property=TimeoutStopSec={FINALIZER_SECONDS}s",
        "--property=ExecStopPost=" + " ".join(finalizer),
        f"--setenv=XDG_RUNTIME_DIR={runtime}",
        f"--setenv=DBUS_SESSION_BUS_ADDRESS={bus}",
        "--expand-environment=yes",
        "--",
        *clean,
        "PATH=/usr/bin:/bin",
        "XDG_RUNTIME_DIR=${XDG_RUNTIME_DIR}",
        "DBUS_SESSION_BUS_ADDRESS=${DBUS_SESSION_BUS_ADDRESS}",
        python,
        "-I",
        "-m",
        _ENTRY,
        "run",
        *args,
    )


def unit_name(attempt: Attempt) -> str:
    """Encode the complete job digest and attempt number for this manager.

    Returns
    -------
    str
        A deterministic name such as khufu-job-<digest>-a1.service.
    """
    return f"khufu-job-{attempt.job.value.hex()}-a{attempt.number}.service"
