"""Publish an already approved projection or inspect verified immutable bytes."""

import json
import typing as typ

from khufu.domain.ledger import Plan
from khufu.schemas.bounds import TOO_LARGE, WIRE_LIMIT, wire_size
from khufu.schemas.envelope import Failure, Success, encode

if typ.TYPE_CHECKING:
    from khufu.domain.ledger import Digest
    from khufu.domain.plans import FrozenPlan
    from khufu.ports.ledger import Ledger


def response(identity: Plan, data: bytes) -> Success | Failure:
    """Budget both commands using the longer command and standard nonce width.

    Returns
    -------
    Success | Failure
        For example, an oversized ledger body returns RESPONSE_TOO_LARGE.
    """
    digest = identity.plan.value.hex()
    name = f"plan_{digest}_{identity.environment.value.hex()}"
    receipt = Success(
        {"plan_id": name, "plan": json.loads(data)},
        summary=name,
    )
    document = encode(receipt, command="plan.create", request_id="req_" + "0" * 16)
    return receipt if wire_size(document) <= WIRE_LIMIT else TOO_LARGE


def publish(
    body: FrozenPlan, environment: Digest, writer: Ledger | None = None
) -> Success | Failure:
    """Preview a trusted projection or commit it to an existing environment.

    Returns
    -------
    Success | Failure
        For example, publish(projection, owner) previews without a writer.

    """
    identity = Plan(body.digest, environment)
    outcome = response(identity, body.encoding)
    if writer is not None and isinstance(outcome, Success):
        with writer.transaction():
            writer.save_plan(identity, body)
    return outcome
