"""Compose installed read operations at the shared protocol boundary."""

import json
import os
import sys
import typing as typ
from pathlib import Path

from khufu.adapters.candidate import selection
from khufu.adapters.workspace import WorkspaceFile
from khufu.application.workspace import inspect_workspace
from khufu.cli.agent_context import Inventory, agent_context
from khufu.cli.discovery import detail, listing
from khufu.cli.protocol import invoke
from khufu.domain import workspace
from khufu.schemas.bounds import Page
from khufu.schemas.contract_fields import ContractError
from khufu.schemas.envelope import Exit, Failure, Success
from khufu.schemas.workspace import WorkspaceError, inspection_failure
from khufu.skills import workflow

if typ.TYPE_CHECKING:
    from khufu.cli.registry import Request


class _ContextPage(Page):
    """Partition a shared page into the public arrays without adding fields."""

    @staticmethod
    def record_cost(item: object, prior: list[object], *, logs: bool) -> int:
        """Measure only the emitted string or command in its destination array.

        Returns
        -------
        int
            Exact cost including a comma only within the same contiguous group.
        """
        same_group = prior and type(prior[-1]) is type(item)
        value = item[0] if isinstance(item, tuple) else item
        return Page.record_cost(value, prior if same_group else [], logs=logs)

    def result(self, items: list[object], cursor: str | None) -> Success:
        """Restore the three arrays after the shared selector bounds the records.

        Returns
        -------
        Success
            The public page with the original continuation.
        """
        fields = dict(self.metadata.result)
        fields["commands"] = [item for item in items if isinstance(item, dict)]
        fields["applications"] = [item for item in items if isinstance(item, str)]
        fields["profiles"] = [item[0] for item in items if isinstance(item, tuple)]
        summary = json.dumps({**fields, "next_cursor": cursor}, separators=(",", ":"))
        return Success(
            fields, summary=summary, truncated=cursor is not None, next_cursor=cursor
        )


_EMPTY = Inventory()


def _context(request: Request, inventory: Inventory = _EMPTY) -> Page | Failure:
    """Supply public inventory only when its providers are installed.

    Returns
    -------
    Page | Failure
        The public index or a fixed selection diagnostic.
    """
    try:
        index = agent_context(request, inventory)
    except ValueError:
        return Failure(
            Exit.INVALID_INPUT, "INVALID_SELECTION", "Unknown command or application."
        )
    revision = json.dumps(index, sort_keys=True)
    commands = typ.cast("list[object]", index.pop("commands"))
    applications = typ.cast("list[str]", index.pop("applications"))
    profiles = typ.cast("list[str]", index.pop("profiles"))
    # Tag profile IDs so equal names in distinct collections stay distinct.
    records = [*commands, *applications, *((name,) for name in profiles)]
    return _ContextPage(records, revision, metadata=Success(index))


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


def _discover(request: Request) -> Success | Failure | Page:
    """Select an explicit local candidate before any checkout access.

    Returns
    -------
    Success | Failure | Page
        Public inventory, one application, or a classified failure.
    """
    path = Path(os.environ.get("KHUFU_WORKSPACE", "khufu.workspace.toml"))
    identifier = request.values.get("identifier")
    contracts = ()
    try:
        path.lstat()
    except FileNotFoundError:
        pass
    except OSError:
        return WorkspaceError("").failure
    else:
        try:
            contracts = inspect_workspace(
                WorkspaceFile(path),
                selection(),
                identifier=identifier if isinstance(identifier, str) else None,
            )
        except (
            workspace.MissingIdentityError,
            workspace.PinMismatchError,
            workspace.ApplicationMismatchError,
            workspace.UnavailableWorkspaceError,
        ) as error:
            return inspection_failure(error)
        except (WorkspaceError, ContractError) as error:
            return error.failure
    match request.command.path:
        case ("app", "get"):
            return detail(contracts)
        case ("app", "list"):
            return listing(contracts)
        case _:
            return _context(request, Inventory(tuple(c.application for c in contracts)))


def dispatch(request: Request) -> Success | Failure | Page:
    """Handle a registered operation without simulating unavailable services.

    For example, a skill-path request resolves the installed Markdown file.

    Returns
    -------
    Success | Failure | Page
        The operation outcome for the shared renderer.
    """
    match request.command.path:
        case ("agent-context",) | ("app", "get" | "list"):
            return _discover(request)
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
