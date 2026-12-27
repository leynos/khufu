"""Run the installed khufu console and return the protocol's exit status.

Dispatch exposes the khufu.cli.agent_context projection as a
khufu.schemas.bounds.Page and resolves the skill through khufu.skills.workflow.
The entry point delegates parsing, rendering and stream selection to
khufu.cli.protocol.invoke so both inspections use the same wire contract.
Profile operations bind khufu.application.profiles.Profiles to the private
FileProfiles store and use the same response renderer.
"""

import json
import os
import sys
import typing as typ
from pathlib import Path

from khufu import job_console
from khufu.adapters.profiles import FileProfiles
from khufu.application.profiles import Profiles
from khufu.cli import profiles as commands
from khufu.cli.agent_context import Inventory, agent_context
from khufu.cli.protocol import invoke
from khufu.cli.registry import setting_pointer
from khufu.domain import profiles as model
from khufu.ports.profiles import IndeterminateWriteError, UnsafeStorageError
from khufu.schemas.bounds import Page
from khufu.schemas.envelope import Exit, Failure, Success
from khufu.skills import workflow

if typ.TYPE_CHECKING:
    import collections.abc as cabc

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


def profile_root(env: cabc.Mapping[str, str]) -> Path:
    """Choose the configuration root before constructing the file adapter.

    Returns
    -------
    Path
        An absolute XDG root or the current user's .config directory.

    Examples
    --------
    >>> profile_root({"XDG_CONFIG_HOME": "/config"}) == Path("/config")
    True
    """
    root = Path(env.get("XDG_CONFIG_HOME", ""))
    return root if root.is_absolute() else Path.home() / ".config"


def _service(env: cabc.Mapping[str, str]) -> Profiles:
    """Bind the host store at the composition boundary.

    Returns
    -------
    Profiles
        Profile operations rooted at the selected configuration directory.
    """
    return Profiles(FileProfiles(profile_root(env)))


def _inspect(request: Request, env: cabc.Mapping[str, str]) -> Page | Failure:
    """Supply only public names to the context projection.

    Returns
    -------
    Page | Failure
        Context or a fixed diagnostic when the inventory cannot be trusted.
    """
    try:
        inventory = Inventory(profiles=_service(env).names())
    except UnsafeStorageError, OSError:
        return Failure(
            Exit.POLICY_REFUSAL,
            "CONTEXT_INVENTORY_UNAVAILABLE",
            "Cannot safely read inventory.",
        )
    return _context(request, inventory)


def _profiles(
    request: Request, env: cabc.Mapping[str, str]
) -> Success | Failure | Page:
    """Keep host errors out of the protocol, including private path names.

    Returns
    -------
    Success | Failure | Page
        A profile operation or fixed failure.
    """
    try:
        return commands.handle(request, _service(env), env)
    except model.InvalidProfileError as exc:
        return Failure(
            Exit.INVALID_INPUT,
            "INVALID_PROFILE",
            "Invalid profile input.",
            field=setting_pointer(exc.setting) or "/profile",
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
    env = os.environ
    match request.command.path:
        case ("agent-context",):
            return _inspect(request, env)
        case ("jobs", _):
            try:
                return job_console.handle(
                    request, lambda: commands.effective(request, _service(env), env)
                )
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
        case ("profile", _):
            return _profiles(request, env)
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
