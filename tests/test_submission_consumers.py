"""Equivalent operation scopes across the real application contract fixtures."""

import dataclasses as dc
import json
from pathlib import Path

from khufu.adapters.ledger import ledger
from khufu.application.jobs import recover
from khufu.application.ledger import append
from khufu.application.submission import acknowledgement, submit
from khufu.cli.descriptors import COMMANDS
from khufu.domain.jobs import State
from khufu.domain.ledger import Digest, Environment, Plan
from khufu.domain.submission import Manager, Receipt, Request
from khufu.schemas.contract import decode
from khufu.schemas.envelope import Exit, Failure, encode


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
    operation = ".".join(request.operation)
    with ledger(path) as store:
        receipt = submit(store, request, owner, owner)
        assert isinstance(receipt, Receipt), "Submission refused"
        assert receipt.created, "Operation reused another job"
        document = encode(
            acknowledgement(receipt), command=operation, request_id="probe"
        )
        ack = json.loads(document)
        assert ack["status"] == "accepted", "Premature success"
        assert ack["job_id"] == "job_" + receipt.job.job.value.hex(), "Wrong identity"
    with ledger(path) as reader:
        assert submit(reader, request, owner, owner) == Receipt(
            receipt.job, created=False
        ), "Replay lost identity"
        assert recover(reader, receipt.job.job).state is State.QUEUED, (
            "Unexpected dispatch"
        )
        changed = dc.replace(request, plan=Plan(Digest.of(b"changed"), env))
        refusal = submit(reader, changed, owner, owner)
        assert isinstance(refusal, Failure), "Changed digest accepted"
        assert refusal.exit is Exit.CONFLICT, "Wrong changed-plan exit"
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
