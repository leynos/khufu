"""Bounded local systemd operations. No stop, restart or remote target."""

import asyncio
import dataclasses as dc
import os
import typing as typ

from khufu.adapters.commands import _systemctl, _systemd_run
from khufu.adapters.commands.service_argv import session_address, worker_argv
from khufu.domain.submission import Manager, Session, Status
from khufu.domain.supervision import Observation, Start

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


def _missing_runtime(runtime: str) -> Status:
    """Distinguish a missing canonical directory from a hidden session.

    Returns
    -------
    Status
        Only a definite absence can qualify for foreground selection.
    """
    try:
        os.lstat(runtime)
    except FileNotFoundError:
        return Status.ABSENT
    except OSError:
        return Status.UNKNOWN
    return Status.UNKNOWN


@dc.dataclass(frozen=True, slots=True)
class UserServices:
    """Launch the installed interpreter against a trusted private ledger."""

    directory: Path

    @staticmethod
    def probe(environment: Digest) -> Manager | None:
        """Check reachability, for example host.probe(environment).

        Returns
        -------
        Manager | None
            A degraded manager is still usable.
        """
        session = UserServices.session(environment)
        if session.status is Status.REACHABLE:
            return Manager(environment, session.uid)
        return None

    @staticmethod
    def session(environment: Digest) -> Session:
        """Observe local evidence, for example host.session(environment).

        Returns
        -------
        Session
            A missing runtime directory can establish absence only without
            overrides. Timeout, hidden configuration and access errors cannot.
        """
        uid = os.getuid()
        runtime, bus = session_address()
        configured = os.getenv("XDG_RUNTIME_DIR")
        address = os.getenv("DBUS_SESSION_BUS_ADDRESS")
        if not uid or "SYSTEMD_BUS_ADDRESS" in os.environ:
            return Session(environment, uid, Status.UNSAFE)
        if configured not in {None, runtime} or address not in {None, bus}:
            return Session(environment, uid, Status.UNSAFE)
        if configured is None:
            status = _missing_runtime(runtime) if address is None else Status.UNKNOWN
            return Session(environment, uid, status)
        result = asyncio.run(
            _run(_systemctl("--user", "is-system-running"), PROBE_SECONDS)
        )
        if result and (result.exit_code, (result.stdout or "").strip()) in {
            (0, "running"),
            (1, "degraded"),
        }:
            return Session(environment, uid, Status.REACHABLE)
        return Session(environment, uid, Status.UNKNOWN)

    def start(self, attempt: Attempt) -> Start:
        """Dispatch once, for example host.start(attempt).

        Returns
        -------
        Start
            Only explicit authorization failures prove denial.
        """
        try:
            command = _systemd_run(*worker_argv(self.directory, attempt))
        except ValueError:
            return Start.DENIED
        result = asyncio.run(_run(command, START_SECONDS))
        if not result:
            return Start.UNCERTAIN
        if result.exit_code == 0:
            return Start.ACCEPTED
        error = (result.stderr or "")[:_OUTPUT_LIMIT]
        return Start.DENIED if "Access denied" in error else Start.UNCERTAIN

    @staticmethod
    def inspect(attempt: Attempt) -> Observation | None:
        """Read an exact unit, for example host.inspect(attempt).

        Returns
        -------
        Observation | None
            One complete property set or uncertainty.
        """
        command = _systemctl("--user", "show", attempt.unit, f"--property={_FIELDS}")
        result = asyncio.run(_run(command, INSPECT_SECONDS))
        if result is None or result.exit_code:
            return None
        return _parse(result.stdout or "")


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
    return Observation(*(values[name] for name in fields))
