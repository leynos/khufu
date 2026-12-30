"""Bounded local systemd operations. No stop, restart or remote target."""

import asyncio
import dataclasses as dc
import os
import signal
import typing as typ

from khufu.adapters.commands import _systemctl, _systemd_run
from khufu.adapters.commands.service_argv import session_address, unit_name, worker_argv
from khufu.domain.submission import Manager, Session, Status
from khufu.domain.supervision import (
    Accepted,
    Activity,
    Load,
    Observation,
    Outcome,
    Start,
    Stop,
    valid_invocation,
)

if typ.TYPE_CHECKING:
    from pathlib import Path

    import cuprum

    from khufu.domain.ledger import Digest
    from khufu.domain.supervision import Attempt

PROBE_SECONDS = 5
START_SECONDS = 15
INSPECT_SECONDS = 5
_FIELDS = "LoadState,ActiveState,Result,InvocationID"
_OUTPUT_LIMIT = 1024


async def _run(command: cuprum.SafeCmd, seconds: int) -> cuprum.CommandResult | None:
    """Bound the client without signalling the service.

    Returns
    -------
    cuprum.CommandResult | None
        None when no reliable reply arrived.
    """
    try:
        async with asyncio.timeout(seconds):
            return await command.run(capture=True, echo=False)
    except OSError, TimeoutError:
        return None


def _manager_status() -> Status:
    """Verify the canonical user session with a bounded status read.

    Returns
    -------
    Status
        A degraded but reachable manager still owns detached work.
    """
    result = asyncio.run(_run(_systemctl("--user", "is-system-running"), PROBE_SECONDS))
    if result is None:
        return Status.UNKNOWN
    reply = (result.exit_code, (result.stdout or "").strip())
    reachable = reply in {(0, "running"), (1, "degraded")}
    return Status.REACHABLE if reachable else Status.UNKNOWN


def _user_service_status(uid: int) -> Status:
    """Corroborate local absence without starting the user's manager.

    Returns
    -------
    Status
        Only a loaded, cleanly inactive service with no job proves absence.
    """
    unit = f"user@{uid}.service"
    command = _systemctl(
        "--system",
        "show",
        unit,
        "--property=Id,LoadState,ActiveState,SubState,MainPID,Job,Result",
        "--all",
    )
    reply = asyncio.run(_run(command, PROBE_SECONDS))
    if reply is None:
        return Status.UNKNOWN
    if reply.exit_code != 0 or reply.stderr:
        return Status.UNKNOWN
    output = reply.stdout or ""
    expected = [
        f"Id={unit}",
        "LoadState=loaded",
        "ActiveState=inactive",
        "SubState=dead",
        "MainPID=0",
        "Job=",
        "Result=success",
    ]
    if len(output) > _OUTPUT_LIMIT or sorted(output.splitlines()) != sorted(expected):
        return Status.UNKNOWN
    return Status.ABSENT


def _missing_runtime(runtime: str, uid: int) -> Status:
    """Distinguish a missing canonical directory from a hidden session.

    Returns
    -------
    Status
        Only a definite absence can qualify for foreground selection.
    """
    try:
        os.lstat(runtime)
    except FileNotFoundError:
        return _user_service_status(uid)
    except OSError:
        return Status.UNKNOWN
    return Status.UNKNOWN


def _session_status(uid: int) -> Status:
    """Check user and bus configuration before contacting the manager.

    Returns
    -------
    Status
        Unsafe for overrides and unknown for inconclusive local evidence.
    """
    runtime, bus = session_address()
    configured = os.getenv("XDG_RUNTIME_DIR")
    address = os.getenv("DBUS_SESSION_BUS_ADDRESS")
    unsafe = (
        not uid,
        "SYSTEMD_BUS_ADDRESS" in os.environ,
        configured not in {None, runtime},
        address not in {None, bus},
    )
    if any(unsafe):
        return Status.UNSAFE
    if configured is None:
        if address is not None or "DBUS_SYSTEM_BUS_ADDRESS" in os.environ:
            return Status.UNKNOWN
        return _missing_runtime(runtime, uid)
    return _manager_status()


@dc.dataclass(frozen=True, slots=True)
class UserServices:
    """Launch the installed interpreter against a trusted private ledger."""

    directory: Path

    @staticmethod
    def probe(environment: Digest) -> Manager | Session | None:
        """Check reachability, for example host.probe(environment).

        Returns
        -------
        Manager | Session | None
            A reachable manager, confirmed absence for replay, or no proof.
        """
        session = UserServices.session(environment)
        if session.status is Status.REACHABLE:
            return Manager(environment, session.uid)
        return session if session.status is Status.ABSENT else None

    @staticmethod
    def session(environment: Digest) -> Session:
        """Observe local evidence, for example host.session(environment).

        Returns
        -------
        Session
            A missing runtime directory requires an independent service read.
            Timeout, hidden configuration and access errors cannot prove absence.
        """
        uid = os.getuid()
        return Session(environment, uid, _session_status(uid))

    def start(self, attempt: Attempt) -> Start | Accepted:
        """Dispatch once, for example host.start(attempt).

        Returns
        -------
        Start | Accepted
            Only explicit authorization failures prove denial.
        """
        try:
            command = _systemd_run(*worker_argv(self.directory, attempt))
        except ValueError:
            return Start.INVALID
        result = asyncio.run(_run(command, START_SECONDS))
        return _launch_result(attempt, result)

    @staticmethod
    def inspect(attempt: Attempt) -> Observation | None:
        """Read an exact unit, for example host.inspect(attempt).

        Returns
        -------
        Observation | None
            One complete property set or uncertainty.
        """
        command = _systemctl(
            "--user", "show", unit_name(attempt), f"--property={_FIELDS}"
        )
        result = asyncio.run(_run(command, INSPECT_SECONDS))
        if result is None or result.exit_code:
            return None
        return _parse(result.stdout or "")


def _launch_result(
    attempt: Attempt, reply: cuprum.CommandResult | None
) -> Start | Accepted:
    """Distinguish a positive receipt from explicit denial or transport loss.

    Returns
    -------
    Start | Accepted
        No inferred failure from a missing response.
    """
    if reply is None:
        return Start.UNCERTAIN
    if reply.exit_code == 0:
        receipt = _receipt(attempt, reply.stdout or "")
        return receipt if isinstance(receipt, Accepted) else Start.INVALID_RECEIPT
    message = (reply.stderr or "").strip()
    return Start.DENIED if message == "Access denied" else Start.MANAGER_EXIT


def _parse(output: str) -> Observation | None:
    """Reject duplicate or truncated properties.

    Returns
    -------
    Observation | None
        A complete property set with no unrecognized keys.
    """
    if len(output) > _OUTPUT_LIMIT:
        return None
    pairs = [line.partition("=") for line in output.splitlines()]
    fields = _FIELDS.split(",")
    values = {key: value for key, sep, value in pairs if sep}
    if len(pairs) != len(fields) or set(values) != set(fields):
        return None
    return _observation(values)


def _observation(values: dict[str, str]) -> Observation | None:
    """Translate a complete property set before evaluating ownership.

    Returns
    -------
    Observation | None
        A bounded observation, or uncertainty for an unknown state.
    """
    identity = values["InvocationID"]
    try:
        load = Load(values["LoadState"])
        activity = Activity(values["ActiveState"])
        result = Outcome(values["Result"])
    except ValueError:
        return None
    if load is Load.ABSENT:
        return _absence(activity, result, identity)
    if identity and not valid_invocation(identity):
        return None
    return Observation(load, activity, result, identity)


def _absence(activity: Activity, result: Outcome, identity: str) -> Observation | None:
    """Reject contradictory absence such as a named active invocation.

    Returns
    -------
    Observation | None
        Confirmed absence only for a unit without an invocation.
    """
    if identity or activity is not Activity.IDLE:
        return None
    return Observation(Load.ABSENT, activity, result, identity)


def _receipt(attempt: Attempt, output: str) -> Start | Accepted:
    """Check both fields, for example _receipt(attempt, reply).

    Returns
    -------
    Start | Accepted
        A bounded identity or an uncertain launch.
    """
    import json

    if len(output) > _OUTPUT_LIMIT:
        return Start.UNCERTAIN
    try:
        pairs = json.loads(output, object_pairs_hook=tuple)
    except ValueError, RecursionError:
        return Start.UNCERTAIN
    required = {"unit", "invocation_id"}
    if not isinstance(pairs, tuple) or len(pairs) != len(required):
        return Start.UNCERTAIN
    fields = dict(pairs)
    uid = fields.get("invocation_id")
    if fields.get("unit") != unit_name(attempt) or not valid_invocation(uid):
        return Start.UNCERTAIN
    return Accepted(uid)


_EXIT_STATUSES = frozenset(str(code) for code in range(256)) | {
    member.name.removeprefix("SIG") for member in signal.Signals
}


def service_stop(result: str | None, status: str | None, event: str) -> Stop:
    """Bound ExecStopPost fields without discarding the finalizer event.

    Returns
    -------
    Stop
        Missing or unknown fields remain uncertain, including exit code 256.
    """
    outcome = Outcome(result).value if result in Outcome else None
    return Stop(outcome, status if status in _EXIT_STATUSES else None, event)
