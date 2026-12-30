"""Render only bounded projections of committed jobs, never worker output."""

import dataclasses as dc
import typing as typ

import espresso

from khufu.domain.ledger import LedgerError

if typ.TYPE_CHECKING:
    import collections.abc as cabc


@dc.dataclass(slots=True)
class Screen(espresso.Msg):
    """A fresh observation or a fixed failure diagnostic."""

    lines: tuple[str, ...]


@dc.dataclass(slots=True)
class Inspector:
    """Read on entry and explicit refresh, for example after pressing r."""

    read: cabc.Callable[[], tuple[str, ...]]
    lines: tuple[str, ...] = ()
    offset: int = 0

    def refresh(self) -> Screen:
        """Read outside the render loop.

        Returns
        -------
        Screen
            For example, an empty ledger displays No jobs.
        """
        try:
            return Screen(self.read() or ("No jobs.",))
        except LedgerError, OSError:
            return Screen(("Job observations unavailable.",))

    def init(self) -> espresso.Cmd:
        """Queue the first read.

        Returns
        -------
        espresso.Cmd
            The refresh command, as for the r key.
        """
        self.lines = ("Loading jobs...",)
        return self.refresh

    def update(self, msg: espresso.Msg) -> tuple[Inspector, espresso.Cmd]:
        """Navigate the fixed viewport and handle detach.

        Returns
        -------
        tuple[Inspector, espresso.Cmd]
            For example, q schedules quit without touching jobs.
        """
        if isinstance(msg, Screen):
            self.lines = msg.lines
            self.offset = 0
        if isinstance(msg, espresso.KeyMsg):
            return self, self.key(str(msg))
        return self, None

    def key(self, key: str) -> espresso.Cmd:
        """Translate inspector keys without accepting arbitrary commands.

        Returns
        -------
        espresso.Cmd
            For example, j scrolls locally and schedules no effect.
        """
        if key == "q":
            return espresso.quit_app
        if key == "r":
            return self.refresh
        delta = {"j": 1, "k": -1}.get(key, 0)
        self.offset = max(0, min(len(self.lines) - 1, self.offset + delta))
        return None

    def view(self) -> str:
        """Draw a bounded history viewport.

        Returns
        -------
        str
            At most sixteen observations and a fixed keyboard legend.
        """
        return "\n".join((
            "Khufu jobs   j/k scroll   r refresh   q detach",
            *self.lines[self.offset : self.offset + 16],
        ))


def inspect_jobs(read: cabc.Callable[[], tuple[str, ...]]) -> None:
    """Run the interactive observer, for example inspect_jobs(read_page)."""
    espresso.Program(Inspector(read), alt_screen=True).run()
