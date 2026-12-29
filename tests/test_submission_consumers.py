"""Equivalent operation scopes across the real application contract fixtures.

Exercise khufu.application.submission and the CLI translation on both consumers.
"""

import dataclasses as dc
import json
import re
import typing as typ
from pathlib import Path

from khufu.adapters.ledger import ledger
from khufu.application.jobs import recover
from khufu.application.ledger import append
from khufu.application.submission import submit
from khufu.cli.descriptors import COMMANDS
from khufu.cli.submission import acknowledgement, failure
from khufu.domain.jobs import State
from khufu.domain.ledger import Digest, Environment, Job, Plan
from khufu.domain.submission import Manager, Receipt, Refusal, Request
from khufu.schemas.contract import decode
from khufu.schemas.envelope import Exit, encode

if typ.TYPE_CHECKING:
    from syrupy.assertion import SnapshotAssertion


def _requests(app: str) -> tuple[Request, ...]:
    """Derive environment and functional run requests from consumer contract bytes.

    Returns
    -------
    tuple[Request,...]
        Distinct canonical operations sharing one frozen input and caller key.
    """
    raw = (
        Path(__file__).parent / "fixtures" / "contracts" / f"{app}.toml"
    ).read_bytes()
    model = decode(raw)
    assert model.application == app, "Wrong application"
    env = Digest.of(model.chart.path.encode())
    plan = Plan(Digest.of(raw), env)
    operations = set()
    if model.chart.values and model.chart.bindings.application_secret:
        operations.add(("environment", "create"))
    if model.checks.functional:
        operations.add(("run", "create"))
    return tuple(
        Request(plan, item.path, Digest.of(b"smoke"))
        for item in COMMANDS
        if item.submits and item.path in operations
    )


def _exercise(path: Path, request: Request) -> str:
    """Check durable replay and conflict for a single operation.

    Returns
    -------
    str
        Acknowledged identity for cross-operation comparisons.
    """
    env = request.plan.environment
    owner = Manager(env, 1000)

    with ledger(path) as store:
        receipt = submit(store, request, owner, owner)
        assert isinstance(receipt, Receipt), "Submission refused"
        assert receipt.created, "Operation reused another job"
        document = encode(
            acknowledgement(receipt),
            command=".".join(request.operation),
            request_id="probe",
        )
        ack = json.loads(document)
        assert ack["status"] == "accepted", "Premature success"
        assert ack["job_id"] == "job_" + receipt.job.job.value.hex(), "Wrong identity"
    with ledger(path) as reader:
        replay = submit(reader, request, owner, owner)
        assert replay == Receipt(receipt.job, created=False), "Replay lost identity"
        mapping = reader.find_submission(request)
        assert mapping == (receipt.job, request.plan), "Wrong durable mapping"
        state = recover(reader, receipt.job.job).state
        assert state is State.QUEUED, "Unexpected dispatch"
        changed = dc.replace(request, plan=Plan(Digest.of(b"changed"), env))
        refusal = submit(reader, changed, owner, owner)
        assert isinstance(refusal, Refusal), "Changed digest accepted"
        assert failure(refusal).exit is Exit.CONFLICT, "Wrong changed-plan exit"
    return ack["job_id"]


def test_contract_scopes(tmp_path: Path) -> None:
    """Hold the caller key and frozen inputs fixed while varying operations."""
    jobs = set()
    for app in ("episodic", "ghillie"):
        requests = _requests(app)
        expected = {Digest.of(b"run.create"), Digest.of(b"environment.create")}
        assert {request.scope for request in requests} == expected, "Wrong scopes"
        assert len({request.key for request in requests}) == 1, "Caller key varied"
        (plan,) = {request.plan for request in requests}
        with ledger(tmp_path) as store:
            append(store, Environment(plan.environment), plan)
        jobs.update(_exercise(tmp_path, request) for request in requests)
    assert len(jobs) == 4, "Environment or operation identities collided"


def test_refusal_channels(snapshot: SnapshotAssertion) -> None:
    """Preserve each machine code, classification and busy-only retry policy."""
    expected = {
        Refusal.USER_MANAGER_UNAVAILABLE: (3, "USER_MANAGER_UNAVAILABLE"),
        Refusal.PLAN_NOT_FOUND: (4, "PLAN_NOT_FOUND"),
        Refusal.IDEMPOTENCY_CONFLICT: (5, "IDEMPOTENCY_CONFLICT"),
        Refusal.LEDGER_FAILURE: (7, "LEDGER_FAILURE"),
        Refusal.LEDGER_BROKEN_REFERENCE: (7, "LEDGER_BROKEN_REFERENCE"),
        Refusal.LEDGER_BUSY: (7, "LEDGER_BUSY"),
        Refusal.LEDGER_INTEGRITY: (7, "LEDGER_INTEGRITY"),
    }
    records = {}
    for reason in Refusal:
        error = failure(reason)
        assert (error.exit, error.code) == expected[reason], "Incorrect refusal"
        assert error.retryable is (reason is Refusal.LEDGER_BUSY), "Wrong retry policy"
        assert error.message.strip(), "Missing refusal message"
        unsafe = re.search(r"[/\\]|[a-f0-9]{64}|secret", error.message, re.IGNORECASE)
        assert unsafe is None, "Unsafe refusal message"
        document = encode(error, command="run.create", request_id="probe")
        records[reason.name] = (int(error.exit), json.loads(document))
    assert records == snapshot, "Submission refusal envelope changed"


def test_acknowledgement(snapshot: SnapshotAssertion) -> None:
    """Check both identities before replacing them in stable transport evidence."""
    job = Job(Digest.of(b"job"), Digest.of(b"plan"), Digest.of(b"environment"))
    outcome = acknowledgement(Receipt(job, created=True))
    record = json.loads(encode(outcome, command="run.create", request_id="probe"))
    assert record["job_id"] == "job_" + job.job.value.hex(), "Wrong accepted job"
    environment = "env_" + job.environment.value.hex()
    assert record["environment_id"] == environment, "Wrong accepted environment"
    assert record["result"]["created"] is True, "Creation flag lost its wire type"
    record.update(job_id="<job>", environment_id="<environment>")
    assert record == snapshot, "Submission acknowledgement changed"
