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


def _request(app: str) -> Request:
    """Derive a frozen request from consumer contract bytes.

    Returns
    -------
    Request
        Canonical run scope and consumer-specific plan and environment.
    """
    (command,) = (
        item for item in COMMANDS if item.path == ("run", "create") and item.submits
    )
    raw = (
        Path(__file__).parent / "fixtures" / "contracts" / f"{app}.toml"
    ).read_bytes()
    model = decode(raw)
    assert model.application == app, "Wrong application"
    env = Digest.of(model.chart.path.encode())
    plan = Plan(Digest.of(raw), env)
    return Request(plan, command.path, Digest.of(b"smoke"))


def test_contract_scopes(tmp_path: Path) -> None:
    """Exercise one operation and caller key with distinct contract inputs."""
    results = {}
    for app in ("episodic", "ghillie"):
        request = _request(app)
        env = request.plan.environment
        owner = Manager(env, 1000)
        with ledger(tmp_path) as store:
            append(store, Environment(env), request.plan)
            receipt = submit(store, request, owner, owner)
            assert isinstance(receipt, Receipt), "Submission refused"
            document = encode(
                acknowledgement(receipt), command="run.create", request_id="probe"
            )
            ack = json.loads(document)
            assert ack["status"] == "accepted", "Premature success"
            assert ack["job_id"] == "job_" + receipt.job.job.value.hex(), (
                "Wrong identity"
            )
            assert request.scope == Digest.of(b"run.create"), (
                "Application leaked into operation"
            )
            results[app] = ack["job_id"]
        with ledger(tmp_path) as reader:
            assert recover(reader, receipt.job.job).state is State.QUEUED, (
                "Unexpected dispatch"
            )
            changed = dc.replace(request, plan=Plan(Digest.of(b"changed"), env))
            refusal = submit(reader, changed, owner, owner)
            assert isinstance(refusal, Failure), "Changed digest accepted"
            assert refusal.exit is Exit.CONFLICT, "Wrong changed-plan exit"
    assert results["episodic"] != results["ghillie"], "Environment identities collided"
