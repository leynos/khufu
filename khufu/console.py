"""Compose installed operations at the shared protocol boundary."""

import json
import os
import sys
import typing as typ

from khufu.adapters.profiles import FileProfiles
from khufu.application.profiles import Profiles
from khufu.cli import profiles as commands
from khufu.cli.agent_context import Inventory, agent_context
from khufu.cli.protocol import invoke
from khufu.domain import profiles as model
from khufu.ports.profiles import IndeterminateWriteError, UnsafeStorageError
from khufu.schemas.bounds import Page
from khufu.schemas.envelope import Exit, Failure, Success
from khufu.skills import workflow

if typ.TYPE_CHECKING:
    from khufu.cli.registry import Request


def _context(request: Request, profiles: Profiles) -> Page | Failure:
    """Supply public inventory only when its providers are installed.

    Returns
    -------
    Page | Failure
        The public index or a fixed selection diagnostic.
    """
    inventory = Inventory(profiles=profiles.names())
    try:
        index = agent_context(request, inventory)
    except ValueError:
        return Failure(
            Exit.INVALID_INPUT, "INVALID_SELECTION", "Unknown command or application."
        )
    revision = json.dumps(index, sort_keys=True, separators=(",", ":"))
    del index["profiles"]
    return Page(inventory.profiles, revision, key="profiles", metadata=Success(index))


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


def _profiles(request: Request) -> Success | Failure | Page:
    """Keep host errors out of the protocol, including private path names.

    Returns
    -------
    Success | Failure | Page
        An inventory, profile operation or fixed failure.
    """
    try:
        profiles = Profiles(FileProfiles.from_environment())
        return (
            _context(request, profiles)
            if request.command.path == ("agent-context",)
            else commands.handle(request, profiles, os.environ)
        )
    except model.InvalidProfileError as exc:
        return Failure(
            Exit.INVALID_INPUT,
            "INVALID_PROFILE",
            "Invalid profile input.",
            field=exc.field,
        )
    except model.MissingProfileError:
        return Failure(
            Exit.MISSING_RESOURCE,
            "PROFILE_MISSING",
            "Profile does not exist.",
            field="/profile",
        )
    except model.ConflictError:
        return Failure(
            Exit.CONFLICT, "PROFILE_EXISTS", "Profile already exists.", field="/profile"
        )
    except IndeterminateWriteError:
        return Failure(
            Exit.INDETERMINATE, "PROFILE_UNCERTAIN", "Read the profile before retrying."
        )
    except UnsafeStorageError, OSError:
        return Failure(
            Exit.POLICY_REFUSAL, "PROFILE_STORAGE", "Cannot safely access profiles."
        )


def dispatch(request: Request) -> Success | Failure | Page:
    """Handle a registered operation without simulating unavailable services.

    For example, a skill-path request resolves the installed Markdown file.

    Returns
    -------
    Success | Failure | Page
        The operation outcome for the shared renderer.
    """
    match request.command.path:
        case ("agent-context",) | ("profile", _):
            return _profiles(request)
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
