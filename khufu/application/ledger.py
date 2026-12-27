"""Coordinate ledger writes and object verification through narrow ports.

The composition boundary supplies the environment and home directory. The
SQLite ledger and private object adapters satisfy the writer and reader ports
without exposing filesystem operations to the application.
"""

import typing as typ
from pathlib import Path

from khufu.domain.ledger import Digest, LedgerError

if typ.TYPE_CHECKING:
    import collections.abc as cabc

    from khufu.domain.ledger import Record
    from khufu.ports.ledger import LedgerWriter, ObjectReader


def ledger_directory(environment: cabc.Mapping[str, str], home: Path) -> Path:
    """Select the user's state directory, for example ~/.local/state/khufu.

    Returns
    -------
    Path
        Candidate directory for verification by the local adapter.
    """
    state = environment.get("XDG_STATE_HOME")
    return (Path(state) if state else home / ".local/state") / "khufu"


def append(store: LedgerWriter, *records: Record) -> None:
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
