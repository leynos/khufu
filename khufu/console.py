"""Run the installed khufu console and return the protocol's exit status.

Dispatch exposes the khufu.cli.agent_context projection as a
khufu.schemas.bounds.Page and resolves the skill through khufu.skills.workflow.
The entry point delegates parsing, rendering and stream selection to
khufu.cli.protocol.invoke so both inspections use the same wire contract.
The profile_host boundary binds profile operations to private storage.
"""

import collections
import functools
import importlib
import os
import sys
import typing as typ
from pathlib import Path

from khufu import job_console, profile_host
from khufu.adapters.ledger import read_ledger
from khufu.application.jobs import activity
from khufu.application.ledger import ledger_directory
from khufu.cli.context_page import context_page as _context
from khufu.cli.protocol import invoke
from khufu.domain import profiles as model
from khufu.ports.profiles import UnsafeStorageError
from khufu.schemas.envelope import Exit, Failure, Success
from khufu.skills import workflow

if typ.TYPE_CHECKING:
    import collections.abc as cabc

    from khufu.cli.registry import Request
    from khufu.schemas.bounds import Page


def _skill(locator: cabc.Callable[[], Path]) -> Success | Failure:
    """Resolve the installed workflow file.

    Returns
    -------
    Success | Failure
        The durable path or an installation failure.
    """
    try:
        path = str(locator())
    except FileNotFoundError:
        return Failure(
            Exit.MISSING_RESOURCE, "SKILL_UNAVAILABLE", "Workflow skill is missing."
        )
    return Success({"path": path}, summary=path)


def observations(directory: Path) -> tuple[str, ...]:
    """Open a fresh reader for one refresh.

    Returns
    -------
    tuple[str, ...]
        An empty window before the first job, for example on a new host.
    """
    if not (directory / "ledger.db").exists():
        return ()
    with read_ledger(directory) as reader:
        return activity(reader)


def _inspect(env: cabc.Mapping[str, str]) -> Success | Failure:
    """Load the optional terminal client only for an interactive request.

    Returns
    -------
    Success | Failure
        For example, redirected input cannot start the inspector.
    """
    if not sys.stdin.isatty() or not sys.stdout.isatty():
        return Failure(
            Exit.INVALID_INPUT, "TERMINAL_REQUIRED", "Interactive terminal required."
        )
    directory = ledger_directory(env, Path.home())
    inspector = importlib.import_module("khufu.tui.inspector")
    inspector.inspect_jobs(functools.partial(observations, directory))
    return Success({}, summary="Detached.")


def _jobs(request: Request, env: cabc.Mapping[str, str]) -> Success | Failure | Page:
    """Resolve profiles for job requests.

    Returns
    -------
    Success | Failure | Page
        For example, invalid profiles refuse job commands.
    """
    try:
        return job_console.handle(request, lambda: profile_host.effective(request, env))
    except (
        model.InvalidProfileError,
        model.MissingProfileError,
        UnsafeStorageError,
    ):
        return Failure(
            Exit.INVALID_INPUT,
            "INVALID_JOB_PROFILE",
            "Cannot resolve job profile.",
        )


def dispatch(
    request: Request,
    *,
    env: cabc.Mapping[str, str],
    locator: cabc.Callable[[], Path] = workflow.skill_path,
) -> Success | Failure | Page:
    """Handle a registered operation without simulating unavailable services.

    For example, a skill-path request resolves the installed Markdown file.

    Returns
    -------
    Success | Failure | Page
        The operation outcome for the shared renderer.
    """
    match request.command.path:
        case ("tui",):
            return _inspect(env)
        case ("agent-context",):
            public = profile_host.inventory(env)
            return public if isinstance(public, Failure) else _context(request, public)
        case ("jobs", _):
            return _jobs(request, env)
        case ("profile", _):
            return profile_host.profiles(request, env)
        case ("skill-path",):
            return _skill(locator)
        case _:
            return Failure(
                Exit.MISSING_RESOURCE,
                "COMMAND_UNAVAILABLE",
                "Command is unavailable in this build.",
            )


def _host_environment() -> cabc.Mapping[str, str]:
    """Supply the Linux account home only when the process lacks a root.

    Returns
    -------
    Mapping
        The process settings plus the standard home fallback if available.
    """
    env = os.environ
    if "HOME" in env or Path(env.get("XDG_CONFIG_HOME", "")).is_absolute():
        return env
    try:
        return collections.ChainMap({"HOME": str(Path.home())}, env)
    except OSError, RuntimeError:
        return env


def main(
    *,
    env: cabc.Mapping[str, str] | None = None,
    locator: cabc.Callable[[], Path] = workflow.skill_path,
) -> int:
    """Run the installed command, for example khufu skill-path --json.

    Returns
    -------
    int
        The protocol exit status.
    """
    operation = functools.partial(
        dispatch, locator=locator, env=_host_environment() if env is None else env
    )
    return invoke(sys.argv[1:], operation, stdout=sys.stdout, stderr=sys.stderr)
