"""Fixed unit and environment grammar shared by probe and service start."""

import os
import re
import sys
import typing as typ

from khufu.adapters.commands.worker_inputs import worker_environment

if typ.TYPE_CHECKING:
    from pathlib import Path

    from khufu.adapters.commands.worker_inputs import Account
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


def worker_argv(directory: Path, attempt: Attempt, account: Account) -> tuple[str, ...]:
    """Build the service and finalizer with a clean environment.

    The service receives the exact variables that creation_host.check_worker
    requires, plus the identity that systemd assigns to this invocation.

    Returns
    -------
    tuple[str, ...]
        Arguments shared by the controlled and real command paths.

    Raises
    ------
    ValueError
        If a path or account value could change the systemd grammar, or the
        account cannot run a worker.
    """
    python = sys.executable
    environment = worker_environment(account)
    paths = (python, str(directory), account.home)
    if not all(
        re.fullmatch(r"/[A-Za-z0-9_./+-]+", path) for path in paths
    ) or not re.fullmatch(r"[A-Za-z0-9_.@-]+", account.name):
        message = "unsupported worker path"
        raise ValueError(message)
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
        "--expand-environment=yes",
        "--",
        *clean,
        *(f"{name}={value}" for name, value in environment.items()),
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
