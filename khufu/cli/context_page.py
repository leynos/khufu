"""Group agent context records for the shared bounded response writer.

Keep the command index separate from optional application details until page
construction. Each record names its destination array so cost and rendering
agree even when an application and profile share the same identifier.
"""

import dataclasses as dc
import json
import typing as typ

from khufu.cli.agent_context import Inventory, VerifiedInventory, agent_context
from khufu.cli.discovery import public_contract
from khufu.schemas import envelope
from khufu.schemas.bounds import Page

if typ.TYPE_CHECKING:
    from khufu.cli.registry import Request


@dc.dataclass(frozen=True, slots=True)
class _Entry:
    """Keep the wire value separate from its destination array."""

    group: str
    value: object


@dc.dataclass(frozen=True, slots=True, kw_only=True)
class _ContextPage(Page):
    """Measure and restore each group in the selected page."""

    groups: tuple[str, ...]

    @staticmethod
    def record_cost(item: object, prior: list[object], *, logs: bool) -> int:
        """Charge a comma only between entries in the same contiguous group.

        Returns
        -------
        int
            Escaped byte cost of the new entry.
        """
        entry = typ.cast("_Entry", item)
        same = prior and typ.cast("_Entry", prior[-1]).group == entry.group
        return Page.record_cost(entry.value, prior if same else [], logs=logs)

    def result(self, items: list[object], cursor: str | None) -> envelope.Success:
        """Restore all groups including empty arrays.

        Returns
        -------
        envelope.Success
            The public response with its continuation.
        """
        groups: dict[str, list[object]] = {name: [] for name in self.groups}
        for entry in typ.cast("list[_Entry]", items):
            groups[entry.group].append(entry.value)
        fields = {**self.metadata.result, **groups}
        summary = json.dumps({**fields, "next_cursor": cursor}, separators=(",", ":"))
        return envelope.Success(
            fields, summary=summary, truncated=cursor is not None, next_cursor=cursor
        )


def _page(
    index: dict[str, object], details: tuple[dict[str, object], ...] | None
) -> Page:
    """Bind all visible groups to one revision before applying the shared limit.

    Returns
    -------
    Page
        Commands, application identifiers, profiles and optional details.
    """
    names: tuple[str, ...] = ("commands", "applications", "profiles")
    if details is not None:
        names = (*names, "application_contracts")
        index["application_contracts"] = details
    revision = json.dumps(index, sort_keys=True)
    records = []
    for group in names:
        values = typ.cast("tuple[object, ...] | list[object]", index.pop(group))
        records.extend(_Entry(group, value) for value in values)
    return _ContextPage(
        records, revision, metadata=envelope.Success(index), groups=names
    )


_EMPTY = Inventory()


def context_page(
    request: Request, inventory: Inventory | VerifiedInventory = _EMPTY
) -> Page | envelope.Failure:
    """Select public facts for an agent-context request.

    Returns
    -------
    Page | envelope.Failure
        The bounded page source or an unknown selection diagnostic.
    """
    try:
        index = agent_context(request, inventory)
    except ValueError:
        return envelope.Failure(
            envelope.Exit.INVALID_INPUT,
            "INVALID_SELECTION",
            "Unknown command or application.",
        )
    selected = request.values.get("application")
    expand = request.values.get("detail") is True or selected is not None
    if not expand or not isinstance(inventory, VerifiedInventory):
        return _page(index, None)
    if inventory.contracts:
        details = tuple(
            public_contract(item)
            for item in inventory.contracts
            if selected is None or item.application == selected
        )
        return _page(index, details)
    return _page(index, None)
