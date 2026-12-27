"""Resolve per-user ledger state and coordinate related writes."""

import os
import typing as typ
from pathlib import Path

from khufu.domain.ledger import Digest, LedgerError

if typ.TYPE_CHECKING:
    from khufu.domain.ledger import Record
    from khufu.ports.ledger import Ledger, ObjectReader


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


def resolve(reader: ObjectReader, reference: Digest) -> bytes:
    """Verify one recovered object, for example resolve(reader, job.plan).

    Returns
    -------
    bytes
        Object bytes matching the ledger identity.

    Raises
    ------
    LedgerError
        If storage cannot return matching private bytes.
    """
    data = reader(reference)
    if Digest.of(data) != reference:
        message = "ledger object mismatch"
        raise LedgerError(message)
    return data
