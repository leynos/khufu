"""Run the installed khufu console and return the protocol's exit status.

Dispatch exposes the khufu.cli.agent_context projection as a
khufu.schemas.bounds.Page and resolves the skill through khufu.skills.workflow.
The entry point delegates parsing, rendering and stream selection to
khufu.cli.protocol.invoke so both inspections use the same wire contract.
The profile_host boundary binds profile operations to private storage.
"""

import collections
import functools
import json
import os
import sys
import typing as typ
from pathlib import Path

from khufu import profile_host
from khufu.cli.agent_context import Inventory, agent_context
from khufu.cli.protocol import invoke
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


def dispatch(
    request: Request, *, env: cabc.Mapping[str, str]
) -> Success | Failure | Page:
    """Handle a registered operation without simulating unavailable services.

    For example, a skill-path request resolves the installed Markdown file.

    Returns
    -------
    Success | Failure | Page
        The operation outcome for the shared renderer.
    """
    match request.command.path:
        case ("agent-context",):
            public = profile_host.inventory(env)
            return public if isinstance(public, Failure) else _context(request, public)
        case ("profile", _):
            return profile_host.profiles(request, env)
        case ("skill-path",):
            return _skill()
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


def main(*, env: cabc.Mapping[str, str] | None = None) -> int:
    """Run the installed command, for example khufu skill-path --json.

    Returns
    -------
    int
        The protocol exit status.
    """
    operation = functools.partial(
        dispatch, env=_host_environment() if env is None else env
    )
    return invoke(sys.argv[1:], operation, stdout=sys.stdout, stderr=sys.stderr)
