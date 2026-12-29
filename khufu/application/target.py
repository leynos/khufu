"""Revalidate a recorded private target inside the caller's environment lock.

The caller supplies fresh observations from the selected client and independent
node-admin view. Keep the same lock, private path and backend through dispatch.
A successful check has no lifetime beyond the immediately following effect.
"""

import dataclasses as dc
import typing as typ
from pathlib import PurePosixPath

from khufu.application import lifecycle
from khufu.application.job_controls import mutation, require_claim
from khufu.application.jobs import record_change, recover
from khufu.domain import bootstrap, ledger
from khufu.domain.jobs import State, TransitionError
from khufu.domain.submission import Mode
from khufu.schemas.envelope import Exit, Failure

if typ.TYPE_CHECKING:
    import collections.abc as cabc

    from khufu.domain import supervision
    from khufu.ports.mutation_lock import MutationLocks
    from khufu.ports.supervision import ControlStore


@dc.dataclass(frozen=True, slots=True)
class Recorded:
    """Authenticated readiness evidence with its private client location."""

    identity: bootstrap.Identity
    kubeconfig: str


@dc.dataclass(frozen=True, slots=True)
class Live:
    """Effective configuration fingerprint and fresh authenticated views."""

    environment_id: str
    fingerprint: str
    kubeconfig: str
    node: bootstrap.Observation


_REFUSED = Failure(
    Exit.POLICY_REFUSAL, "TARGET_MISMATCH", "Target verification failed."
)


def _matches(recorded: Recorded, current: Live) -> bool:
    """Match client selection and effective inputs independently of node identity.

    Returns
    -------
    bool
        Whether both observations refer to the recorded environment.
    """
    request = recorded.identity.request
    path = PurePosixPath(recorded.kubeconfig)
    return all((
        path.is_absolute(),
        path.root == "/",
        path.parent != PurePosixPath("/"),
        "\x00" not in recorded.kubeconfig,
        path.name == "kubeconfig",
        ".." not in path.parts,
        str(path) == recorded.kubeconfig,
        current.kubeconfig == recorded.kubeconfig,
        current.environment_id == request.environment_id,
        current.fingerprint == request.fingerprint,
    ))


def guard(
    recorded: Recorded, observe: cabc.Callable[[], Live | Failure | None]
) -> Failure | None:
    """Require a second live check immediately before a single effect.

    For example, guard(recorded, observe) returns exit six on marker drift.
    The observer returns None for missing evidence or a classified Failure
    for a separate infrastructure issue. The caller must stop on any failure.

    Returns
    -------
    Failure | None
        A redacted refusal, an existing failure, or None after two matches.
    """
    try:
        return _inspect(recorded, observe)
    except bootstrap.TargetMismatchError:
        return _REFUSED


def _require_environment(recorded: Recorded, expected: ledger.Digest) -> None:
    """Compare the requested environment to the claimed job.

    Raises
    ------
    TargetMismatchError
        If this claim cannot authorize a first observation.
    """
    name = recorded.identity.request.environment_id
    if ledger.Digest.of(name.encode("ascii")) != expected:
        raise bootstrap.TargetMismatchError


def _inspect(
    recorded: Recorded,
    observe: cabc.Callable[[], Live | Failure | None],
) -> Failure | None:
    """Distinguish a local rejection from a forwarded observer failure.

    Returns
    -------
    Failure | None
        The observer failure or two successful matches.

    Raises
    ------
    TargetMismatchError
        If either sample is missing or disagrees with the recorded identity.
    """
    for _ in range(2):
        current = observe()
        if isinstance(current, Failure):
            return current
        if current is None or not _matches(recorded, current):
            raise bootstrap.TargetMismatchError
        bootstrap.recheck(recorded.identity, current.node)
    return None


def dispatch(
    recorded: Recorded,
    observe: cabc.Callable[[], Live | Failure | None],
    command: cabc.Callable[[Recorded], Failure | None],
) -> Failure | None:
    """Check under the worker's lock and immediately issue one bound command.

    For example, dispatch(recorded, observe, apply) refuses a changed second
    sample before apply receives the recorded target.

    Returns
    -------
    Failure | None
        The first failed observation or the admitted command's result.
    """
    refusal = guard(recorded, observe)
    if refusal is not None:
        return refusal
    return command(recorded)


@dc.dataclass(frozen=True, slots=True)
class TargetWorker:
    """Own one controlled verification window outside any existing worker lock."""

    owner: supervision.Worker
    locks: MutationLocks
    timeout: float

    def dispatch(
        self,
        store: ControlStore,
        recorded: Recorded,
        observe: cabc.Callable[[], Live | Failure | None],
        command: cabc.Callable[[Recorded], Failure | None],
    ) -> Failure | None:
        """Reserve the job environment for both samples and one controlled effect.

        For example, worker.dispatch(store, recorded, sample, apply) refuses
        a different environment before reading any client evidence.

        Returns
        -------
        Failure | None
            The target refusal, observer failure or single command result.
        """
        with mutation(store, self.locks, self.owner, timeout=self.timeout) as job:
            with store.transaction():
                self._require_current(store, job)

            def sample() -> Live | Failure | None:
                """Recheck the claim before trusting a blocking read.

                Returns
                -------
                Live | Failure | None
                    A fresh observation or a forwarded observer failure.
                """
                try:
                    return observe()
                finally:
                    with store.transaction():
                        self._require_current(store, job)

            try:
                _require_environment(recorded, job.environment)
                failure = _inspect(recorded, sample)
            except bootstrap.TargetMismatchError:
                self._record_refusal(store, job)
                return _REFUSED
            if failure is not None:
                return failure
            with store.transaction():
                self._require_current(store, job)
            return command(recorded)

    def _require_current(self, store: ControlStore, job: ledger.Job) -> None:
        """Check authority inside the caller's reserved writer transaction.

        Raises
        ------
        TransitionError
            For stale ownership, missing controls or pending work.
        """
        if require_claim(store, self.owner) != job:
            raise TransitionError
        if store.execution_mode(job.job) is not Mode.SUPERVISED:
            raise TransitionError
        if not store.has_open_control(job) or lifecycle.unresolved(
            recover(store, job.job)
        ):
            raise TransitionError

    def _record_refusal(self, store: ControlStore, job: ledger.Job) -> None:
        """Recheck even when an observer raised before returning its sample.

        Raises
        ------
        TransitionError
            If the written receipt fails its independent readback.
        """
        with store.transaction():
            self._require_current(store, job)
            record_change(store, job.job, recover(store, job.job), State.FAILED)
            store.save_target_refusal(self.owner)
            if store.target_refusal(job.job) != self.owner.attempt:
                raise TransitionError
