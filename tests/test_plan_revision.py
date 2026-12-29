"""Verify lossless source identity across approval, projection and storage."""

import contextlib
import dataclasses as dc
import json
import sqlite3
import typing as typ

import pytest

from khufu.adapters.ledger import ledger, read_ledger
from khufu.application.checks import PlannedChecks, plan_checks
from khufu.application.ledger import append
from khufu.domain import ledger as m
from khufu.domain.checks import CheckRefusal, Reason
from khufu.domain.plans import freeze
from tests.test_checks import _episodic_review
from tests.test_plan_digest import witness

if typ.TYPE_CHECKING:
    from pathlib import Path

_ENV = m.Digest.of(b"revision")
_PREFIX = "a" * 40
_LONG = _PREFIX + "b" * 24
_BAD = (
    "f" * 39,
    "f" * 41,
    "f" * 63,
    "f" * 65,
    "A" * 40,
    "F" * 64,
    "g" + _PREFIX[1:],
    _PREFIX + "z" * 24,
    _PREFIX + "\n",
    _LONG + "\n",
    None,
    42,
    True,
    [],
)


@pytest.mark.parametrize("revision", [_PREFIX, _LONG])
def test_reviewed_revision(tmp_path: Path, revision: str) -> None:
    """Preserve every reviewed character through a separate reader."""
    contract, _, _, review = _episodic_review()
    grant = dc.replace(review, revision=revision)
    planned = plan_checks(contract, revision, (grant,))
    assert isinstance(planned, PlannedChecks), "Valid revision rejected"
    assert planned.approvals == (grant,), "Lost exact approval"
    plan = freeze(dc.replace(witness(), revision=planned.revision))
    key = m.Plan(plan.digest, _ENV)
    with ledger(tmp_path) as writer:
        append(writer, m.Environment(_ENV))
        with writer.transaction():
            writer.save_plan(key, plan)
    with read_ledger(tmp_path) as observer:
        encoded = observer.plan_body(key)
    assert encoded == plan.encoding, "Readback changed the plan"
    assert json.loads(encoded)["revision"] == revision, "Revision truncated"


def test_shared_prefix() -> None:
    """Two long revisions differing only in the last digit remain distinct."""
    other = _LONG[:-1] + "c"
    contract, _, _, review = _episodic_review()
    grant = dc.replace(review, revision=_LONG)
    refused = plan_checks(contract, other, (grant,))
    assert isinstance(refused, CheckRefusal), "Accepted a prefix grant"
    assert refused.reason is Reason.HOST_TRUST, "Unexpected refusal"
    first = freeze(dc.replace(witness(), revision=_LONG))
    second = freeze(dc.replace(witness(), revision=other))
    assert first.digest != second.digest, "Lost revision suffix"


@pytest.mark.parametrize("revision", _BAD)
def test_invalid_revision(revision: object) -> None:
    """Malformed inputs produce the documented refusal at both boundaries."""
    contract, _, _, _ = _episodic_review()
    value = typ.cast("str", revision)
    assert plan_checks(contract, value) == CheckRefusal(Reason.REVISION), (
        "Invalid source identity admitted"
    )
    inputs = dc.replace(witness(), revision=value)
    with pytest.raises(ValueError, match="Invalid plan inputs"):
        freeze(inputs)


@pytest.mark.parametrize("revision", _BAD)
def test_invalid_stored_revision(tmp_path: Path, revision: object) -> None:
    """A matching digest must not let malformed revision data pass inspection."""
    document = json.loads(freeze(witness()).encoding)
    document["revision"] = revision
    data = json.dumps(document, sort_keys=True, separators=(",", ":")).encode()
    digest = m.Digest.of(data)
    key = m.Plan(digest, _ENV)
    with ledger(tmp_path) as writer:
        append(writer, m.Environment(_ENV), key)
    with contextlib.closing(sqlite3.connect(tmp_path / "ledger.db")) as db, db:
        db.execute(
            "INSERT INTO plan_bodies VALUES (?,?,?)", (digest.value, _ENV.value, data)
        )
    with (
        read_ledger(tmp_path) as observer,
        pytest.raises(m.LedgerError, match="unavailable plan body"),
    ):
        observer.plan_body(key)
