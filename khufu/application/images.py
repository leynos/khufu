"""Apply the shared durable step protocol to a single image build."""

import dataclasses as dc
import typing as typ

from khufu.application.jobs import record_change
from khufu.domain.image_receipts import ImageReceipt, Phase
from khufu.domain.images import BuildFailedError

if typ.TYPE_CHECKING:
    from khufu.domain.ledger import Digest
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
    reserved = ImageReceipt.reserve(frozen.plan)
    with store.transaction():
        record_change(store, job, reserved.intent(step))
        store.save_image(job, step, reserved)
    pending = dc.replace(reserved, phase=Phase.DISPATCHING)
    with store.transaction():
        store.save_image(job, step, pending)
    exit_code = None
    try:
        identity = frozen.build()
    except BuildFailedError as error:
        identity = None
        exit_code = error.exit_code
    phase = Phase.SUCCEEDED if identity is not None else Phase.FAILED
    completed = dc.replace(pending, phase=phase, identity=identity, exit_code=exit_code)
    outcome = completed.observation(step)
    if outcome is not None:
        with store.transaction():
            record_change(store, job, outcome)
            store.save_image(job, step, completed)
    return identity
