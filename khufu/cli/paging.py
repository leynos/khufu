"""Connect generated command capabilities to the shared bounded response policy.

A producer may expose an ordered summary through Page. Only commands with the
registered cursor option can publish a non-final page. Reuse the same envelope
and sizing rules for summaries, lists and logs.
"""

import dataclasses as dc
import typing as typ

from khufu.schemas.bounds import Page, select_page
from khufu.schemas.envelope import Exit, Failure, Success

if typ.TYPE_CHECKING:
    from khufu.cli.registry import Request


def resolve_response(
    request: Request, command: str, outcome: Success | Failure | Page, request_id: str
) -> Success | Failure:
    """Resolve the response for an already executed operation.

    Returns
    -------
    Success | Failure
        A renderable outcome. For example, report.get
        selects checks with the parsed limit and cursor.
    """
    if not isinstance(outcome, Page):
        return outcome
    selected = select_page(outcome, command, request.values, request_id)
    if not isinstance(selected, Success) or selected.next_cursor is None:
        return selected
    if any(item.name == "cursor" for item in request.command.parameters):
        return selected
    return Failure(
        Exit.INTERNAL,
        "CONTINUATION_UNAVAILABLE",
        "This command cannot resume the selected collection.",
    )


class NamePage(Page):
    """Render a terminal listing only after the shared selector bounds it."""

    def result(self, items: list[object], cursor: str | None) -> Success:
        """Show the selected names and any continuation.

        Returns
        -------
        Success
            The standard machine page with its public terminal summary.
        """
        lines = [str(name) for name in items] or [self.metadata.summary]
        if cursor:
            lines.append(f"--cursor {cursor}")
        return dc.replace(super().result(items, cursor), summary="\n".join(lines))
