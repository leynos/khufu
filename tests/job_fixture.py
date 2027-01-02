"""Build a known job graph and immutable typed declarations for tests."""

import typing as typ

from khufu.application.ledger import append
from khufu.domain import jobs as j
from khufu.domain import ledger as m

if typ.TYPE_CHECKING:
    from khufu.ports.ledger import Ledger

JOB = m.Digest.of(b"job")
STEP = m.Digest.of(b"step")
FIRST = j.Intent(
    STEP,
    m.Digest.of(b"first"),
    j.Effect.MIGRATE,
    m.Digest.of(b"inputs"),
    m.Digest.of(b"observer"),
    j.Retry.SAFE,
    j.Recovery.OBSERVE,
)


def enqueue(store: Ledger) -> None:
    """Insert a job and its step as a single transaction."""
    env = m.Digest.of(b"environment")
    plan = m.Digest.of(b"plan")
    append(
        store,
        m.Environment(env),
        m.Plan(plan, env),
        m.Job(JOB, plan, env),
        m.Step(STEP, JOB),
    )


def observed(result: j.Result) -> j.Observation:
    """Bind evidence to the first attempt.

    Returns
    -------
    j.Observation
        A synthetic typed result.
    """
    return j.Observation(STEP, FIRST.attempt, result, m.Digest.of(b"evidence"))
