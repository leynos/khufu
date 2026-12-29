"""Drive the installed image worker within a transient systemd user unit.

The companion host test copies this file outside the source tree. No checkout
test helpers or development dependencies are available in the installed runtime.
"""

import contextlib
import dataclasses as dc
import os
import sys
import typing as typ
from pathlib import Path
from unittest import mock

import khufu
from khufu.adapters.commands import _podman, _systemctl, images
from khufu.adapters.commands.images import require_local
from khufu.adapters.commands.supervision import _observation
from khufu.adapters.frozen import Frozen, freeze
from khufu.adapters.ledger import ledger, read_ledger
from khufu.adapters.mutation_lock import EnvironmentLocks
from khufu.application.images import ImageWorker, execute
from khufu.application.jobs import advance, recover
from khufu.application.ledger import append
from khufu.application.supervision import claim
from khufu.domain import ledger as m
from khufu.domain.image_receipts import Phase
from khufu.domain.images import IdentityMismatchError, Inputs, StaleBuildError
from khufu.domain.jobs import Result, State
from khufu.domain.supervision import Attempt, Worker

if typ.TYPE_CHECKING:
    import collections.abc as cabc

    from khufu.ports.supervision import ControlStore


def _require(condition: object, message: str) -> None:
    """Fail the probe even when Python optimization is enabled.

    Raises
    ------
    AssertionError
        A required observation was absent.
    """
    if not condition:
        raise AssertionError(message)


def _observed[T](value: T | None) -> T:
    """Require a persisted record before inspecting its fields.

    Returns
    -------
    T
        The retained observation.

    Raises
    ------
    AssertionError
        A required ledger entry is absent.
    """
    if value is None:
        message = "Missing durable evidence"
        raise AssertionError(message)
    return value


@contextlib.contextmanager
def _reject(kind: type[Exception], expected: str | None = None) -> cabc.Generator[None]:
    """Require a particular refusal from the installed runtime.

    Yields
    ------
    None
        One guarded operation.
    """
    try:
        yield
    except kind as error:
        _require(expected is None or str(error) == expected, "Unexpected refusal")
    else:
        _require(condition=False, message="Missing refusal")


def _tag_status(frozen: Frozen, operation: typ.Literal["exists", "rm"]) -> int:
    """Check or remove one reservation through the local Podman catalogue.

    Returns
    -------
    int
        The unmodified Podman status for the requested operation.
    """
    require_local()
    command = _podman("--remote=false", "image", operation, frozen.plan.name)
    return command.run_sync().exit_code


def _absent(frozen: Frozen) -> None:
    """Distinguish Podman's absent status from an unavailable engine."""
    _require(_tag_status(frozen, "exists") == 1, "Cannot establish tag absence")


def _controls(frozen: Frozen) -> None:
    """Check policy without invoking a root process or connecting remotely."""
    with (
        mock.patch.object(os, "geteuid", return_value=0),
        _reject(ValueError, "Local rootless Podman required"),
    ):
        require_local()
    for selector in ("CONTAINER_HOST", "CONTAINER_CONNECTION"):
        with (
            mock.patch.dict(os.environ, {selector: "unexpected"}),
            _reject(ValueError, "Local rootless Podman required"),
        ):
            require_local()
    invalid = dc.replace(frozen.plan, nonce="invalid")
    with _reject(ValueError, "Invalid image reservation"):
        images.image_build(invalid, frozen.stage)


def _worker(store: ControlStore, owner: Worker, state: Path) -> ImageWorker:
    """Match the actual systemd invocation before claiming this fixture job.

    Returns
    -------
    ImageWorker
        A claimant bound to the private ledger.
    """
    query = _systemctl(
        "--user",
        "show",
        sys.argv[1],
        "--property=InvocationID,ActiveState,LoadState,Result",
    ).run_sync()
    _require(query.exit_code == 0 and query.stdout, "Missing worker observation")
    seen = _observation(
        dict(line.split("=", 1) for line in (query.stdout or "").splitlines())
    )
    invocation = os.environ["INVOCATION_ID"]
    _require(seen and seen.running and seen.matches(invocation), "Wrong invocation")
    with store.transaction():
        store.save_worker(owner)
    _require(claim(store, owner.attempt, invocation, seen), "Job claim rejected")
    return ImageWorker(owner, EnvironmentLocks(state), timeout=0)


def _drift(
    store: ControlStore, worker: ImageWorker, step: m.Digest, frozen: Frozen
) -> None:
    """Reject a changed stage before recording an intent or building."""
    marker = frozen.stage / "unexpected"
    marker.write_bytes(b"drift")
    with _reject(StaleBuildError):
        execute(store, worker, step, frozen)
    _require(not recover(store, worker.owner.attempt.job).attempts, "Unexpected intent")
    _require(not (frozen.stage.parent / "iid").exists(), "Unexpected build ID")
    _absent(frozen)
    marker.unlink()
    frozen.verify()


def _build(frozen: Frozen, state: Path) -> str:
    """Run a durable build and independently reopen its successful attempt.

    Returns
    -------
    str
        Confirmed image identity.
    """
    plan = frozen.plan
    env = m.Digest.of(b"installed-build")
    key = m.Digest.of(plan.fingerprint.encode())
    job = plan.attempt
    step = m.Digest.of(b"build")
    with ledger(state) as store:
        append(
            store,
            m.Environment(env),
            m.Plan(key, env),
            m.Job(job, key, env),
            m.Step(step, job),
        )
        worker = _worker(
            store, Worker(Attempt(job), os.environ["INVOCATION_ID"]), state
        )
        _drift(store, worker, step, frozen)
        identity = execute(store, worker, step, frozen) or ""
        _require(identity, "Build returned no identity")
        advance(store, job, State.SUCCEEDED)
    with read_ledger(state) as reader:
        (attempt,) = recover(reader, job).attempts
        outcome = _observed(attempt.outcome)
        _require(attempt.intent.inputs == key, "Wrong inputs")
        _require(
            outcome.result == Result.SUCCESS,
            "Failed attempt",
        )
        _require(outcome.evidence == m.Digest.of(identity.encode()), "Wrong evidence")
        receipt = _observed(reader.image_receipt(job, step, plan.attempt))
        _require(receipt.phase == Phase.SUCCEEDED, "Missing receipt")
        _require(receipt.identity == identity, "Receipt identity mismatch")
        _require(receipt.name == plan.name and receipt.nonce == plan.nonce, "Wrong tag")
    return identity


def _remove(frozen: Frozen, identity: str) -> None:
    """Require the original ID file and an independent tag lookup before removal."""
    iid = frozen.stage.parent / "iid"
    _require(
        images.verify_identity(frozen.plan, iid) == identity, "Ownership uncertain"
    )
    _require(_tag_status(frozen, "rm") == 0, "Tag removal failed")
    _absent(frozen)
    print("removed verified tag", frozen.plan.name, identity)


def _attempt(source: Path, workspace: Path) -> Frozen:
    """Exercise one private reservation and falsify a mismatched inspection.

    Returns
    -------
    Frozen
        The completed reservation without a retained local tag.
    """
    workspace.mkdir(mode=0o700)
    frozen = freeze(source, workspace, Inputs("linux/amd64", "Dockerfile"))
    _controls(frozen)
    _absent(frozen)
    identity = _build(frozen, workspace / "state")
    try:
        frozen.verify()
        corrupt = workspace / "wrong-id"
        corrupt.write_text("0" * 64, encoding="ascii")
        with _reject(IdentityMismatchError):
            images.verify_identity(frozen.plan, corrupt)
    finally:
        _remove(frozen, identity)
    return frozen


def main() -> None:
    """Run two fresh attempts, for example via installed_image_build.py."""
    _require(Path(khufu.__file__).is_relative_to(sys.prefix), "Checkout import")
    root = Path.cwd()
    source = root / "context"
    source.mkdir(mode=0o700)
    (source / "Dockerfile").write_text(
        "FROM scratch\nCOPY data /data\n", encoding="ascii"
    )
    (source / "data").write_text(root.name, encoding="ascii")
    first = _attempt(source, root / "first")
    second = _attempt(source, root / "second")
    _require(first.plan.attempt != second.plan.attempt, "Reused reservation")
    _require(first.plan.fingerprint == second.plan.fingerprint, "Unexpected drift")
    print("both attempts verified")


if __name__ == "__main__":
    main()
