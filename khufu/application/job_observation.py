"""Take one coherent history and outcome sample per independent observer poll."""

import dataclasses as dc
import math
import time
import typing as typ

from khufu.application.jobs import replay
from khufu.domain.jobs import State, TransitionError
from khufu.domain.ledger import LedgerError

if typ.TYPE_CHECKING:
    import collections.abc as cabc

    from khufu.domain.jobs import Change
    from khufu.domain.ledger import Digest
    from khufu.ports.supervision import JobObserver


@dc.dataclass(frozen=True, slots=True)
class Clock:
    """Supply one monotonic time base for waiting and sleeping."""

    monotonic: cabc.Callable[[], float] = time.monotonic
    sleep: cabc.Callable[[float], None] = time.sleep


SYSTEM_CLOCK = Clock()


@dc.dataclass(frozen=True, slots=True)
class Reading:
    """Keep terminal evidence together with the state from the same poll."""

    state: State
    refused: bool = False
    busy: bool = False


def _require_refusal_edge(changes: tuple[Change, ...], state: State) -> None:
    """Reject a refusal attached to an ordinary reconciliation failure.

    Raises
    ------
    LedgerError
        If the last transition did not move from running to failed.
    """
    previous = next((c for c in reversed(changes[:-1]) if isinstance(c, State)), None)
    if state is not State.FAILED or previous is not State.RUNNING:
        message = "inconsistent target refusal"
        raise LedgerError(message)


def _sample(store: JobObserver, job: Digest) -> Reading:
    """Bind the refusal to the running-to-failed edge before releasing the snapshot.

    Returns
    -------
    Reading
        A consistent observation, including any verified lock expiry.

    Raises
    ------
    LedgerError
        For an invalid replay or a refusal with no matching failed edge.
    """
    with store.observation():
        changes = store.history(job)
        refused = store.target_refusal(job) is not None
        try:
            state = replay(changes).state
        except TransitionError:
            message = "invalid observed job history"
            raise LedgerError(message) from None
        if refused:
            _require_refusal_edge(changes, state)
        busy = state is State.INTERRUPTED and store.lock_conflict(job)
        return Reading(state, refused=refused, busy=busy)


def observe(
    store: JobObserver, job: Digest, *, wait: float | None, clock: Clock
) -> Reading | None:
    """Read public job evidence, for example observe(store, job, wait=1, clock=clock).

    Returns
    -------
    Reading | None
        A verified reading or None on observer deadline expiry.
    """
    return poll(lambda: _sample(store, job), wait, clock)


def poll(
    sample: cabc.Callable[[], Reading], wait: float | None, clock: Clock
) -> Reading | None:
    """Share one deadline loop across state-only and classified observations.

    Returns
    -------
    Reading | None
        One plain sample, the first settled sample or None on deadline expiry.

    Raises
    ------
    ValueError
        If the caller supplies an invalid observation period.
    """
    if wait is None:
        return sample()
    if not math.isfinite(wait) or wait < 0:
        message = "invalid observer timeout"
        raise ValueError(message)
    deadline = clock.monotonic() + wait
    while True:
        current = sample()
        if current.state not in {State.QUEUED, State.RUNNING, State.RECONCILING}:
            return current
        remaining = deadline - clock.monotonic()
        if remaining <= 0:
            return None
        clock.sleep(min(remaining, 0.1))
