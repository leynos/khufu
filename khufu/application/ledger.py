"""Resolve per-user ledger state and coordinate related writes."""

import os
import typing as typ
from pathlib import Path

if typ.TYPE_CHECKING:
    from khufu.domain.ledger import Record
    from khufu.ports.ledger import Ledger


def ledger_directory() -> Path:
    """Select the user's state directory, for example ~/.local/state/khufu.

    Returns
    -------
    Path
        Candidate directory for verification by the local adapter.
    """
    state = os.environ.get("XDG_STATE_HOME")
    return (Path(state) if state else Path.home() / ".local/state") / "khufu"


def append(store: Ledger, *records: Record) -> None:
    """Persist related rows together, for example append(store, plan, job)."""
    with store.transaction():
        for record in records:
            store.insert(record)
