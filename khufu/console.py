"""Compose installed read operations at the shared protocol boundary."""

import json
import sys
import typing as typ

from khufu.cli.agent_context import agent_context
from khufu.cli.protocol import invoke
from khufu.schemas.envelope import Exit, Failure, Success
from khufu.skills import workflow

if typ.TYPE_CHECKING:
    from khufu.cli.registry import Request


def _context(request: Request) -> Success | Failure:
    """Supply public inventory only when its providers are installed.

    Returns
    -------
    Success | Failure
        The public index or a fixed selection diagnostic.
    """
    try:
        index = agent_context(request)
    except ValueError:
        return Failure(
            Exit.INVALID_INPUT, "INVALID_SELECTION", "Unknown command or application."
        )
    return Success(index, summary=json.dumps(index, separators=(",", ":")))


def _skill() -> Success | Failure:
    """Resolve the installed workflow file.

    Returns
    -------
    Success | Failure
        The durable path or an installation failure.
    """
    try:
        path = str(workflow.skill_path())
    except FileNotFoundError:
        return Failure(
            Exit.MISSING_RESOURCE, "SKILL_UNAVAILABLE", "Workflow skill is missing."
        )
    return Success({"path": path}, summary=path)


def dispatch(request: Request) -> Success | Failure:
    """Handle a registered operation without simulating unavailable services.

    For example, a skill-path request resolves the installed Markdown file.

    Returns
    -------
    Success | Failure
        The operation outcome for the shared renderer.
    """
    match request.command.path:
        case ("agent-context",):
            return _context(request)
        case ("skill-path",):
            return _skill()
        case _:
            return Failure(
                Exit.MISSING_RESOURCE,
                "COMMAND_UNAVAILABLE",
                "Command is unavailable in this build.",
            )


def main() -> int:
    """Run the installed command, for example khufu skill-path --json.

    Returns
    -------
    int
        The protocol exit status.
    """
    return invoke(sys.argv[1:], dispatch, stdout=sys.stdout, stderr=sys.stderr)
