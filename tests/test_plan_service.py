"""Exercise the public scoped reader and projection publication boundary."""

import dataclasses as dc
import functools
import io
import json
import sqlite3
from pathlib import Path

from pytest_bdd import given, scenarios, then, when

from khufu import console
from khufu.adapters.ledger import ledger
from khufu.application.checks import HostApproval
from khufu.application.ledger import append
from khufu.application.plan_projection import project
from khufu.application.plan_service import publish
from khufu.cli.protocol import invoke
from khufu.domain.ledger import Digest, Environment
from khufu.domain.plans import FrozenPlan, freeze
from khufu.schemas.bounds import TOO_LARGE, WIRE_LIMIT
from khufu.schemas.contract import decode
from khufu.schemas.envelope import Success
from tests.submission_fixture import ENV, snapshot
from tests.test_plan_bindings import _snapshot
from tests.test_plan_digest import witness

scenarios("features/plan_service.feature")
type Stored = tuple[Path, str, FrozenPlan]


def _projection(name: str) -> FrozenPlan:
    """Resolve the checked declarations for a controlled image witness.

    Returns
    -------
    FrozenPlan
        The actual #94 projection for this fixture.
    """
    inputs, raw, evidence = _snapshot(name)
    reviews = tuple(
        HostApproval(name, inputs.revision, item)
        for item in decode(raw).checks.ordered
        if item.executor == "host"
    )
    body = project(inputs, raw, evidence, reviews)
    assert isinstance(body, FrozenPlan), "Projection refused"
    return body


def _invoke(root: Path, expected: int, *args: str) -> dict:
    """Check one bounded machine response through the actual registry.

    Returns
    -------
    dict
        Parsed document from the expected stream.
    """
    out, err = io.StringIO(), io.StringIO()
    dispatch = functools.partial(console.dispatch, env={"XDG_STATE_HOME": str(root)})
    status = invoke(["plan", *args, "--json"], dispatch, stdout=out, stderr=err)
    assert status == expected, "Wrong plan exit"
    payload, silent = (err, out) if expected else (out, err)
    assert not silent.getvalue(), "Mixed channels"
    raw = payload.getvalue()
    assert len(raw.encode()) <= WIRE_LIMIT, "Oversized response"
    assert "\x1b" not in raw, "Decorated JSON"
    return json.loads(raw)


def _commit(root: Path, name: str) -> Stored:
    """Compare a preview to its durable publication.

    Returns
    -------
    Stored
        The reader root, scoped ID and independent digest witness.
    """
    body = _projection(name)
    preview = publish(body, ENV)
    assert isinstance(preview, Success), "Preview refused"
    state = root / "khufu"
    with ledger(state) as store:
        append(store, Environment(ENV))
        result = publish(body, ENV, store)
        assert result == preview, "Commit changed the preview"
        before = snapshot(state)
        assert publish(body, ENV, store) == result, "Replay changed receipt"
        assert snapshot(state) == before, "Replay changed data"
    return root, str(result.result["plan_id"]), body


@given("a committed Ghillie plan", target_fixture="stored")
def ghillie(tmp_path: Path) -> Stored:
    """Commit through the application service.

    Returns
    -------
    Stored
        A scoped Ghillie plan.
    """
    return _commit(tmp_path, "ghillie")


@when("its scoped identifier is requested", target_fixture="document")
def retrieve(stored: Stored) -> dict:
    """Read the exact immutable projection.

    Returns
    -------
    dict
        Decoded protocol result.
    """
    root, identifier, _ = stored
    return _invoke(root, 0, "get", identifier)


@then("the stored projection is returned unchanged")
def compare_body(stored: Stored, document: dict) -> None:
    """Verify every canonical byte independently of the reader."""
    _, identifier, body = stored
    result = document["result"]
    assert result["plan_id"] == identifier, "Wrong scope"
    encoded = json.dumps(result["plan"], sort_keys=True, separators=(",", ":")).encode()
    assert encoded == body.encoding, "Changed projection"
    assert Digest.of(encoded) == body.digest, "Digest changed"


@when("another environment is requested", target_fixture="document")
def wrong_scope(stored: Stored) -> dict:
    """Replace the environment only.

    Returns
    -------
    dict
        Missing-resource error.
    """
    root, identifier, _ = stored
    return _invoke(root, 4, "get", identifier.replace(ENV.value.hex(), "0" * 64))


@then("no plan is disclosed")
def not_found(document: dict) -> None:
    """Prevent any projection from leaking on a miss."""
    assert document["error"]["code"] == "PLAN_NOT_FOUND", "Wrong missing code"
    assert "result" not in document, "Exposed missing plan"


def test_reopen(tmp_path: Path) -> None:
    """Repeat an Episodic read through independent SQLite connections."""
    stored = _commit(tmp_path, "episodic")
    before = snapshot(tmp_path / "khufu")
    compare_body(stored, retrieve(stored))
    compare_body(stored, retrieve(stored))
    not_found(wrong_scope(stored))
    assert snapshot(tmp_path / "khufu") == before, "Reader modified ledger"


def test_no_storage(tmp_path: Path) -> None:
    """Parsing and unavailable evidence cannot create a state directory."""
    reference = "plan_" + "1" * 64 + "_" + "2" * 64
    not_found(_invoke(tmp_path, 4, "get", reference))
    for malformed in (reference[:-1], reference.upper(), "plan_7e4c"):
        error = _invoke(tmp_path, 2, "get", malformed)
        assert error["error"]["code"] == "INVALID_PLAN_ID", "Malformed ID passed"
    for extra in ([], ["--dry-run"]):
        result = _invoke(
            tmp_path, 6, "create", "--app", "ghillie", "--suite", "smoke", *extra
        )
        assert result["error"]["code"] == "PLAN_UNQUALIFIED", "Invented evidence"
    assert not list(tmp_path.iterdir()), "Created storage on refusal"


def test_oversize(tmp_path: Path) -> None:
    """An indivisible body must fit the response before either row is written."""
    body = freeze(dc.replace(witness(), application="a" * WIRE_LIMIT))
    with ledger(tmp_path) as store:
        append(store, Environment(ENV))
        before = snapshot(tmp_path)
        assert publish(body, ENV, store) == TOO_LARGE, "Oversized plan accepted"
        assert snapshot(tmp_path) == before, "Partial plan persisted"


def test_corrupt(tmp_path: Path) -> None:
    """A changed body must never be shown, even under the original identity."""
    _, identifier, _ = ghillie(tmp_path)
    state = tmp_path / "khufu"
    db = sqlite3.connect(state / "ledger.db")
    try:
        db.execute("UPDATE plan_bodies SET body=?", (b"{}",))
        db.commit()
    finally:
        db.close()
    before = snapshot(state)
    result = _invoke(tmp_path, 6, "get", identifier)
    assert result["error"]["code"] == "PLAN_STORAGE", "Corrupt body exposed"
    assert snapshot(state) == before, "Corrupt record repaired on read"
