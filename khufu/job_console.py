"""Compose durable job commands without giving observers a writer connection.

The executable owns the systemd and filesystem adapters. Registry parsing,
request identity, cursor bounds and interruption handling remain shared.
"""

import os
import typing as typ
from pathlib import Path

from khufu.adapters.commands.stop import stop
from khufu.adapters.commands.supervision import UserServices
from khufu.adapters.ledger import ledger, read_ledger
from khufu.adapters.mutation_lock import EnvironmentLocks
from khufu.application import lifecycle
from khufu.application.job_controls import SYSTEM_CLOCK
from khufu.application.ledger import ledger_directory
from khufu.cli import jobs
from khufu.domain.jobs import State
from khufu.domain.ledger import Digest, Job, LedgerBusyError, LedgerError
from khufu.ports.mutation_lock import LockBusyError
from khufu.schemas.envelope import Exit, Failure, Success

if typ.TYPE_CHECKING:
    import collections.abc as cabc

    from khufu.cli.profiles import Explanation
    from khufu.cli.registry import Request
    from khufu.ports.supervision import ControlStore, RetentionStore
    from khufu.schemas.bounds import Page


def _cancel(directory: Path, store: ControlStore, job: Job) -> Success | Failure:
    """Request a verified stop, for example jobs cancel JOB.

    Returns
    -------
    Success | Failure
        Durable state or explicit uncertainty when cancellation is pending.
    """
    state = lifecycle.cancel(
        store,
        job.job,
        stop,
        clock=SYSTEM_CLOCK,
        inspect=UserServices(directory).inspect,
    )
    if state in {
        State.QUEUED,
        State.RUNNING,
        State.RECONCILING,
        State.INTERRUPTED,
        State.INDETERMINATE,
    }:
        return Failure(
            Exit.INDETERMINATE,
            "CANCELLATION_UNCONFIRMED",
            "Cancellation is not confirmed.",
            job_id=jobs.identity(job.job),
        )
    return jobs.status(job, state)


def _retention_refusal(name: str, inspection: lifecycle.Inspection) -> Failure:
    """Distinguish missing inspection evidence from an observed foreign unit.

    Returns
    -------
    Failure
        Only an unavailable inspection permits a retry.
    """
    if inspection is lifecycle.Inspection.UNKNOWN:
        return Failure(
            Exit.INDETERMINATE,
            "JOB_INSPECTION_UNAVAILABLE",
            "Service inspection unavailable. Job retained.",
            job_id=name,
            retryable=True,
        )
    return Failure(
        Exit.POLICY_REFUSAL,
        "JOB_ORPHAN",
        "A service without a matching invocation was found. Job retained.",
        job_id=name,
    )


def _prune(directory: Path, store: RetentionStore, job: Job) -> Success | Failure:
    """Apply the explicit single-job retention rule.

    Returns
    -------
    Success | Failure
        A tombstone receipt or a refusal for an ineligible job.
    """
    name = jobs.identity(job.job)
    inspection = lifecycle.inspect_ownership(
        store, job.job, UserServices(directory).inspect
    )
    if inspection in {lifecycle.Inspection.UNKNOWN, lifecycle.Inspection.ORPHAN}:
        return _retention_refusal(name, inspection)
    if inspection is not lifecycle.Inspection.NO_ORPHAN or not lifecycle.prune(
        store, job.job
    ):
        return Failure(
            Exit.POLICY_REFUSAL,
            "JOB_RETAINED",
            "Job is ineligible for pruning.",
            job_id=name,
        )
    return Success({"pruned": True}, job_id=name, summary=f"Pruned {name}")


def _resume(
    directory: Path, request: Request, job: Job, settings: Explanation
) -> Success | Failure | State:
    """Enter reconciliation under the same environment lock as execution.

    Returns
    -------
    Success | Failure | State
        A bounded preview or an explicit reconciliation outcome.
    """
    timeout = jobs.duration(request, "timeout")
    if isinstance(timeout, Failure):
        return timeout
    budget = settings["settings"].get("deadline_seconds")
    seconds = timeout or (float(budget["value"]) if budget else 5.0)
    source = "flags" if timeout else (budget["source"] if budget else "defaults")
    raw = request.values.get("idempotency_key")
    if raw is not None and not str(raw).strip():
        return Failure(
            Exit.INVALID_INPUT, "INVALID_IDEMPOTENCY_KEY", "Expected a non-empty key."
        )
    key = Digest.of(raw.encode()) if isinstance(raw, str) else None
    if request.values.get("dry_run"):
        return Success(
            {"dry_run": True, "timeout_seconds": seconds, "source": source},
            job_id=jobs.identity(job.job),
        )
    with (
        EnvironmentLocks(directory).hold(job.environment, seconds),
        ledger(directory) as store,
    ):
        try:
            state = lifecycle.resume(
                store,
                job,
                key=key,
                observers=lifecycle.Observers(UserServices(directory).inspect),
            )
        except ValueError:
            return Failure(
                Exit.CONFLICT, "RESUME_CONFLICT", "Job or recovery key changed."
            )
    return state


def _resume_response(
    directory: Path, request: Request, job: Job, state: State
) -> Success | Failure:
    """Read the selected outcome after releasing the mutation lock.

    Returns
    -------
    Success | Failure
        A bounded observation or a reconciliation refusal.
    """
    if state in {State.INTERRUPTED, State.RECONCILING, State.INDETERMINATE}:
        return Failure(
            Exit.INDETERMINATE,
            "RECONCILIATION_REQUIRED",
            "External effects require reconciliation.",
            job_id=jobs.identity(job.job),
        )
    with read_ledger(directory) as reader:
        return jobs.get(reader, job, request)


def _execute(
    request: Request, settings: cabc.Callable[[], Explanation]
) -> Success | Failure | Page:
    """Bind the selected identity to storage before control operations.

    Returns
    -------
    Success | Failure | Page
        One observer response or one control result.
    """
    operation = request.command.path[1]
    directory = ledger_directory(os.environ, Path.home())
    exists = (directory / "ledger.db").is_file()
    if operation == "list":
        if not exists:
            return jobs.listing(None, request)
        with read_ledger(directory) as reader:
            return jobs.listing(reader, request)
    job = _select(directory, request, exists=exists)
    if not isinstance(job, Job):
        return job
    return _control(directory, request, job, settings)


def _select(
    directory: Path, request: Request, *, exists: bool
) -> Job | Success | Failure:
    """Check exact identity without opening a writer.

    Returns
    -------
    Job | Success | Failure
        The selected job for controls, or a completed observation.
    """
    reference = jobs.reference(request)
    if isinstance(reference, Failure):
        return reference
    if not exists:
        return jobs.MISSING
    with read_ledger(directory) as reader:
        identity = reader.selected(reference)
        job = reader.lookup(Job, identity) if identity else None
        if not job:
            return jobs.MISSING
        if request.command.path[1] == "get":
            return jobs.get(reader, job, request)
        return job


def _control(
    directory: Path,
    request: Request,
    job: Job,
    settings: cabc.Callable[[], Explanation],
) -> Success | Failure:
    """Bind the matching control to the selected job.

    Returns
    -------
    Success | Failure
        A bounded public result for the registered operation.
    """
    operation = request.command.path[1]
    if operation == "resume":
        wait = jobs.duration(request, "wait_timeout")
        if isinstance(wait, Failure):
            return wait
        result = _resume(directory, request, job, settings())
        if isinstance(result, State):
            return _resume_response(directory, request, job, result)
        return result
    with ledger(directory) as store:
        if operation == "cancel":
            return _cancel(directory, store, job)
        return _prune(directory, store, job)


def handle(
    request: Request, settings: cabc.Callable[[], Explanation]
) -> Success | Failure | Page:
    """Run a registered job operation with classified storage diagnostics.

    Returns
    -------
    Success | Failure | Page
        For example, an unavailable mutation lock returns retryable conflict.
    """
    try:
        return _execute(request, settings)
    except LockBusyError, LedgerBusyError:
        return Failure(
            Exit.CONFLICT,
            "JOB_BUSY",
            "Job storage or environment is busy.",
            retryable=True,
        )
    except LedgerError, OSError:
        return Failure(
            Exit.POLICY_REFUSAL, "JOB_STORAGE", "Cannot safely access job storage."
        )
