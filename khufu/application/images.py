"""Apply the shared durable step protocol to a single image build."""

import dataclasses as dc
import typing as typ

from khufu.application.job_controls import mutation
from khufu.application.jobs import record_change, recover
from khufu.domain.image_receipts import ImageReceipt, Phase
from khufu.domain.images import BuildFailedError

if typ.TYPE_CHECKING:
    from khufu.domain.ledger import Digest
    from khufu.domain.supervision import Worker
    from khufu.ports import images, ledger, mutation_lock, supervision


@dc.dataclass(frozen=True, slots=True)
class ImageWorker:
    """Bind the durable claimant to the ledger's mutation locks and wait limit."""

    owner: Worker
    locks: mutation_lock.MutationLocks
    timeout: float


def execute(
    store: supervision.ControlStore,
    worker: ImageWorker,
    step: Digest,
    frozen: images.FrozenBuild,
) -> str | None:
    """Build under the verified worker's exclusive environment lock.

    Returns
    -------
    str | None
        A confirmed ID or definite failure, for example a non-zero Podman exit.
    """
    with mutation(store, worker.locks, worker.owner, timeout=worker.timeout) as job:
        return _dispatch(store, job.job, step, frozen)


def _dispatch(
    store: ledger.Ledger, job: Digest, step: Digest, frozen: images.FrozenBuild
) -> str | None:
    """Record intent, then the actual image ID reference or definite failure.

    Returns
    -------
    str | None
        A confirmed ID on success. An interrupted attempt retains its intent.
    """
    frozen.verify()
    reserved = ImageReceipt.reserve(frozen.plan)
    with store.transaction():
        record_change(store, job, recover(store, job), reserved.intent(step))
        store.save_image(job, step, reserved)
    pending = reserved.advance(Phase.DISPATCHING)
    with store.transaction():
        store.save_image(job, step, pending)
    try:
        identity = frozen.build()
    except BuildFailedError as error:
        completed = pending.advance(Phase.FAILED, exit_code=error.exit_code)
    else:
        completed = pending.advance(Phase.SUCCEEDED, identity=identity)
    outcome = completed.observation(step)
    if outcome is not None:
        with store.transaction():
            record_change(store, job, recover(store, job), outcome)
            store.save_image(job, step, completed)
    return completed.identity
