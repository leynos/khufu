"""Apply the shared durable step protocol to a single image build."""

import typing as typ

from khufu.application.jobs import advance
from khufu.domain import jobs
from khufu.domain.ledger import Digest

if typ.TYPE_CHECKING:
    from khufu.ports.images import FrozenBuild
    from khufu.ports.ledger import Ledger


def execute(
    store: Ledger, job: Digest, step: Digest, frozen: FrozenBuild
) -> str | None:
    """Record intent, then the actual image ID reference or definite failure.

    Returns
    -------
    str | None
        A confirmed ID on success. An interrupted attempt retains its intent.
    """
    frozen.verify()
    plan = frozen.plan
    intent = jobs.Intent(
        step,
        plan.attempt,
        jobs.Effect.BUILD,
        Digest.of(plan.fingerprint.encode()),
        Digest.of(plan.name.encode()),
        jobs.Retry.NEVER,
        jobs.Recovery.NO_REPLAY,
    )
    advance(store, job, intent)
    identity = frozen.build()
    result = jobs.Result.SUCCESS if identity else jobs.Result.FAILURE
    evidence = Digest.of((identity or "failed").encode())
    advance(store, job, jobs.Observation(step, plan.attempt, result, evidence))
    return identity
