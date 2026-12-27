"""Revalidate a recorded private target inside the caller's environment lock.

The caller supplies fresh observations from the selected client and independent
node-admin view. Keep the same lock, private path and backend through dispatch.
A successful check has no lifetime beyond the immediately following effect.
"""

import dataclasses as dc
import typing as typ
from pathlib import PurePosixPath

from khufu.domain.bootstrap import TargetMismatchError, recheck
from khufu.schemas.envelope import Exit, Failure

if typ.TYPE_CHECKING:
    import collections.abc as cabc

    from khufu.domain.bootstrap import Identity, Observation


@dc.dataclass(frozen=True, slots=True)
class Recorded:
    """Authenticated readiness evidence with its private client location."""

    identity: Identity
    kubeconfig: str


@dc.dataclass(frozen=True, slots=True)
class Live:
    """Effective configuration fingerprint and fresh authenticated views."""

    environment_id: str
    fingerprint: str
    kubeconfig: str
    node: Observation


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
        for _ in range(2):
            current = observe()
            if isinstance(current, Failure):
                return current
            if current is None or not _matches(recorded, current):
                return _REFUSED
            recheck(recorded.identity, current.node)
    except TargetMismatchError:
        return _REFUSED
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
