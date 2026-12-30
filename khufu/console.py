"""Run the installed khufu console and return the protocol's exit status.

Dispatch exposes the khufu.cli.agent_context projection as a
khufu.schemas.bounds.Page and resolves the skill through khufu.skills.workflow.
The entry point delegates parsing, rendering and stream selection to
khufu.cli.protocol.invoke so both inspections use the same wire contract.
The profile_host boundary binds profile operations to private storage.
Doctor routes host observations through diagnosis and CLI redaction.
"""

import collections
import functools
import os
import sys
import typing as typ
from pathlib import Path

from khufu import profile_host
from khufu.adapters.doctor import inspect_host
from khufu.application.doctor import diagnose
from khufu.cli.context_page import context_page as _context
from khufu.cli.doctor import response
from khufu.cli.protocol import invoke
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


def dispatch(
    request: Request,
    *,
    env: cabc.Mapping[str, str] | None,
    locator: cabc.Callable[[], Path] = workflow.skill_path,
) -> Success | Failure | Page:
    """Handle a registered operation without simulating unavailable services.

    For example, a skill-path request resolves the installed Markdown file.

    Returns
    -------
    Success | Failure | Page
        The operation outcome for the shared renderer.
    """
    if request.command.path == ("doctor",):
        inherited = os.environ if env is None else env
        return response(diagnose(inspect_host(os.geteuid(), inherited)))
    if env is None:
        env = _host_environment()
    match request.command.path:
        case ("agent-context",):
            public = profile_host.inventory(env)
            return public if isinstance(public, Failure) else _context(request, public)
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
    operation = functools.partial(dispatch, locator=locator, env=env)
    return invoke(sys.argv[1:], operation, stdout=sys.stdout, stderr=sys.stderr)
