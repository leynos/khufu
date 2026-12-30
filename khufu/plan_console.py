"""Read verified projections through a scoped, read-only ledger connection."""

import re
import typing as typ
from pathlib import Path

from khufu.adapters.ledger import read_ledger
from khufu.adapters.ledger_schema import restore_digest
from khufu.application.ledger import ledger_directory
from khufu.application.plan_service import response
from khufu.domain.ledger import LedgerError, Plan
from khufu.schemas.envelope import Exit, Failure, Success

if typ.TYPE_CHECKING:
    import collections.abc as cabc

    from khufu.cli.registry import Request

_MISSING = Failure(Exit.MISSING_RESOURCE, "PLAN_NOT_FOUND", "Plan not found.")
_REFERENCE = re.compile(r"plan_([0-9a-f]{64})_([0-9a-f]{64})")


def handle(request: Request, env: cabc.Mapping[str, str]) -> Success | Failure:
    """Select both digests before touching the ledger.

    Returns
    -------
    Success | Failure
        For example, an abbreviated reference fails before opening SQLite.
    """
    if request.command.path != ("plan", "get"):
        return Failure(
            Exit.POLICY_REFUSAL,
            "PLAN_UNQUALIFIED",
            "A qualified platform lock and source snapshot are required.",
        )
    value = request.values.get("identifier")
    match = _REFERENCE.fullmatch(value) if isinstance(value, str) else None
    if not match:
        return Failure(
            Exit.INVALID_INPUT,
            "INVALID_PLAN_ID",
            "Expected a full scoped plan identifier.",
        )
    plan = restore_digest(bytes.fromhex(match[1]))
    scope = restore_digest(bytes.fromhex(match[2]))
    try:
        directory = ledger_directory(env, Path.home())
        if not (directory / "ledger.db").is_file():
            return _MISSING
        with read_ledger(directory) as reader:
            identity = reader.lookup(Plan, plan, scope)
            if identity is None:
                return _MISSING
            return response(identity, reader.plan_body(identity))
    except LedgerError, OSError:
        return Failure(
            Exit.POLICY_REFUSAL, "PLAN_STORAGE", "Cannot safely read plan storage."
        )
