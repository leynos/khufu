"""Bounded local systemd operations. No stop, restart or remote target."""

import asyncio
import dataclasses as dc
import os
import typing as typ

from khufu.adapters.commands import _systemctl, _systemd_run
from khufu.adapters.commands.service_argv import session_address, worker_argv
from khufu.adapters.commands.worker_inputs import current_account
from khufu.domain.submission import Manager
from khufu.domain.supervision import Accepted, Observation, Start, valid_invocation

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
        runtime, bus = session_address()
        if not os.getuid() or os.getenv("XDG_RUNTIME_DIR") != runtime:
            return None
        if os.getenv("DBUS_SESSION_BUS_ADDRESS", bus) != bus or os.getenv(
            "SYSTEMD_BUS_ADDRESS"
        ):
            return None
        result = asyncio.run(
            _run(_systemctl("--user", "is-system-running"), PROBE_SECONDS)
        )
        if not result:
            return None
        state = (result.stdout or "").strip()
        if (result.exit_code, state) in {
            (0, "running"),
            (1, "degraded"),
        }:
            return Manager(environment, os.getuid())
        return None

    def start(self, attempt: Attempt) -> Start | Accepted:
        """Dispatch once, for example host.start(attempt).

        Returns
        -------
        Start | Accepted
            Only explicit authorization failures prove denial.
        """
        try:
            argv = worker_argv(self.directory, attempt, current_account())
            command = _systemd_run(*argv)
        except OSError, ValueError:
            return Start.DENIED
        result = asyncio.run(_run(command, START_SECONDS))
        if not result:
            return Start.UNCERTAIN
        if result.exit_code == 0:
            return _receipt(attempt, result.stdout or "")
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
    if fields.get("unit") != attempt.unit or not isinstance(uid, str):
        return Start.UNCERTAIN
    if not valid_invocation(uid):
        return Start.UNCERTAIN
    return Accepted(uid)
