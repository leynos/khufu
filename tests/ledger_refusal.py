"""Check that unsafe storage never reaches the ledger context body.

Location and schema tests share this assertion to require the expected
domain failure before a caller could access the SQLite connection.
"""

import typing as typ

import pytest

from khufu.adapters.ledger import ledger, read_ledger
from khufu.domain.ledger import LedgerError

if typ.TYPE_CHECKING:
    import sqlite3
    from pathlib import Path


def require_refusal(path: Path, reason: str, *, read_only: bool = False) -> None:
    """Fail if SQLite reaches the body of a refused storage context."""
    access = read_ledger if read_only else ledger
    with pytest.raises(LedgerError, match=reason), access(path):
        pytest.fail(f"Ledger opened despite {reason} refusal")


def remove_worker_extensions(db: sqlite3.Connection) -> None:
    """Restore the pre-event worker layout for legacy migration fixtures."""
    db.executescript(
        "DROP TABLE image_receipts; DROP TABLE controls; DROP TABLE worker_events;"
    )


def remove_mode_extensions(
    db: sqlite3.Connection, *, keep_modes: bool = False, keep_plans: bool = False
) -> None:
    """Remove schema layers in child-first order from a disposable fixture."""
    statements = "DROP TABLE local_refusals; DROP TABLE target_refusals;"
    statements += "DROP TABLE readiness; DROP TABLE creation_requests;"
    if not keep_plans:
        statements += "DROP TABLE plan_bodies;"
    if not keep_modes:
        statements += "DROP TABLE execution_modes;"
    db.executescript(statements)
