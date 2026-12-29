"""Write canonical plan bindings through the existing ledger transaction."""

import typing as typ

from khufu.adapters.ledger_schema import bind_digest
from khufu.domain import ledger as model

if typ.TYPE_CHECKING:
    import sqlite3


def insert_plan(db: sqlite3.Connection, identity: model.Plan, encoding: bytes) -> None:
    """Bind the plan reference and body in the caller's transaction.

    Raises
    ------
    LedgerError
        If no writer owns the transaction.
    """
    if not db.in_transaction:
        message = "ledger transaction required"
        raise model.LedgerError(message)
    key = bind_digest(identity.plan), bind_digest(identity.environment)
    db.execute("INSERT INTO plans VALUES (?,?) ON CONFLICT DO NOTHING", key)
    db.execute(
        "INSERT INTO plan_bodies VALUES (?,?,?) ON CONFLICT DO NOTHING",
        (*key, encoding),
    )
