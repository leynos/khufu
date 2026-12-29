"""Compose the generated command registry and the shared response protocol.

For discovery, combine the candidate and workspace adapters with the workspace
inspection service. The CLI discovery and agent context projections share the
same verified contracts, page selector and machine output boundary.

Dispatch resolves the skill through khufu.skills.workflow and delegates
parsing, rendering and stream selection to khufu.cli.protocol.invoke.
"""

import dataclasses as dc
import functools
import os
import sys
import typing as typ
from pathlib import Path

from khufu.adapters.candidate import selection
from khufu.adapters.workspace import WorkspaceFile
from khufu.application.workspace import inspect_workspace
from khufu.cli.agent_context import VerifiedInventory
from khufu.cli.context_page import context_page as _context
from khufu.cli.discovery import detail, listing
from khufu.cli.protocol import invoke
from khufu.domain import workspace
from khufu.schemas.contract_fields import ContractError
from khufu.schemas.envelope import Exit, Failure, Success
from khufu.schemas.workspace import WorkspaceError, inspection_failure
from khufu.skills import workflow

if typ.TYPE_CHECKING:
    import collections.abc as cabc

    from khufu.cli.registry import Request
    from khufu.domain.contract import Contract
    from khufu.schemas.bounds import Page


@dc.dataclass(frozen=True, slots=True)
class _Settings:
    """Keep process configuration at the installed entry point."""

    path: Path
    environment: cabc.Mapping[str, str]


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


def _discover(
    request: Request, path: Path, environment: cabc.Mapping[str, str]
) -> Success | Failure | Page:
    """Inspect an explicit workspace before projecting the requested operation.

    Discard operating system error details because they may contain host paths.

    Returns
    -------
    Success | Failure | Page
        Public inventory, one application, or a classified failure.
    """
    identifier = request.values.get("identifier")
    try:
        source = WorkspaceFile.locate(path)
        contracts = (
            ()
            if source is None
            else inspect_workspace(
                source,
                selection(environment),
                identifier=identifier if isinstance(identifier, str) else None,
            )
        )
    except OSError:
        return WorkspaceError("").failure
    except (
        workspace.MissingIdentityError,
        workspace.PinMismatchError,
        workspace.ApplicationMismatchError,
        workspace.UnavailableWorkspaceError,
    ) as error:
        return inspection_failure(error)
    except (WorkspaceError, ContractError) as error:
        return error.failure
    return _project(request, contracts)


def _project(
    request: Request, contracts: tuple[Contract, ...]
) -> Success | Failure | Page:
    """Project validated contracts without opening the workspace again.

    Returns
    -------
    Success | Failure | Page
        The public result requested by the caller.
    """
    match request.command.path:
        case ("app", "get"):
            return detail(contracts)
        case ("app", "list"):
            return listing(contracts)
        case _:
            return _context(request, VerifiedInventory(contracts))


def dispatch(
    request: Request,
    *,
    settings: _Settings | None = None,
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
        case ("agent-context",) | ("app", "get" | "list"):
            if settings is None:
                return _project(request, ())
            return _discover(request, settings.path, settings.environment)
        case ("skill-path",):
            return _skill(locator)
        case _:
            return Failure(
                Exit.MISSING_RESOURCE,
                "COMMAND_UNAVAILABLE",
                "Command is unavailable in this build.",
            )


def main(*, locator: cabc.Callable[[], Path] = workflow.skill_path) -> int:
    """Run the installed command, for example khufu skill-path --json.

    Returns
    -------
    int
        The protocol exit status.
    """
    path = Path(os.environ.get("KHUFU_WORKSPACE", "khufu.workspace.toml"))
    operation = functools.partial(
        dispatch, locator=locator, settings=_Settings(path, os.environ)
    )
    return invoke(sys.argv[1:], operation, stdout=sys.stdout, stderr=sys.stderr)
