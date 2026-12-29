"""Translate registered job requests into public ledger observations.

The console supplies storage and process ownership. This boundary translates
arguments and outcomes only. All clients share the same history and lifecycle
services, including clients which disconnect while waiting.
"""

import dataclasses as dc
import json
import re
import typing as typ

from khufu.application.job_controls import observe
from khufu.cli.paging import NamePage
from khufu.domain.jobs import State
from khufu.schemas.envelope import Exit, Failure, Success

if typ.TYPE_CHECKING:
    from khufu.cli.registry import Request
    from khufu.domain import ledger as model
    from khufu.ports import ledger, supervision

MISSING = Failure(Exit.MISSING_RESOURCE, "JOB_NOT_FOUND", "Job not found.")
_INVALID = Failure(
    Exit.INVALID_INPUT, "INVALID_JOB_ID", "Expected a full job identifier."
)
_OUTCOMES = {
    State.FAILED: (Exit.EXECUTION_FAILURE, "JOB_FAILED", "Job failed."),
    State.CANCELLED: (Exit.EXECUTION_FAILURE, "JOB_CANCELLED", "Job was cancelled."),
    State.TIMED_OUT: (Exit.DEADLINE, "JOB_TIMED_OUT", "Job deadline expired."),
    State.INTERRUPTED: (Exit.INDETERMINATE, "JOB_INTERRUPTED", "Job was interrupted."),
    State.INDETERMINATE: (
        Exit.INDETERMINATE,
        "JOB_INDETERMINATE",
        "Job outcome is uncertain.",
    ),
}


def listing(store: supervision.JobIndex) -> NamePage:
    """List only durable identifiers, for example listing(observer).

    Returns
    -------
    Page
        An ordered snapshot whose revision changes on creation or pruning.
    """
    identities = []
    after = None
    while batch := store.job_ids(after=after):
        identities.extend(identity(job) for job in batch)
        after = batch[-1]
    return NamePage(
        identities, json.dumps(identities), metadata=Success({}, summary="No jobs.")
    )


def reference(request: Request) -> bytes | Failure:
    """Decode a full reference without treating a prefix as ownership.

    Returns
    -------
    bytes | Failure
        Bytes for an exact lookup, or a refusal before a destructive command.
    """
    field = "job" if request.command.path[-1] == "prune" else "identifier"
    value = request.values.get(field)
    if value is None:
        return Failure(
            Exit.POLICY_REFUSAL,
            "RETENTION_SELECTION_REQUIRED",
            "Select one eligible job with --job.",
        )
    if not isinstance(value, str) or not re.fullmatch(r"job_[0-9a-f]{64}", value):
        return dc.replace(_INVALID, field="/" + field)
    return bytes.fromhex(value[4:])


def duration(request: Request, key: str) -> float | Failure | None:
    """Decode a bounded duration, for example 60s or 250ms.

    Returns
    -------
    float | Failure | None
        Positive seconds, an invalid argument or no override.
    """
    value = request.values.get(key)
    if value is None:
        return None
    if key == "wait_timeout" and request.values.get("wait") is False:
        return Failure(
            Exit.INVALID_INPUT,
            "WAIT_DISABLED",
            "Cannot set a deadline with waiting disabled.",
        )
    match = re.fullmatch(r"([1-9][0-9]{0,8})(ms|s|m|h)", str(value))
    if not match:
        return Failure(
            Exit.INVALID_INPUT,
            "INVALID_DURATION",
            "Expected a positive duration.",
            field="/" + key,
        )
    return int(match[1]) * {"ms": 0.001, "s": 1.0, "m": 60.0, "h": 3600.0}[match[2]]


def identity(job: model.Digest) -> str:
    """Encode the same identifier as a submission receipt.

    Returns
    -------
    str
        For example, identity(job) has the job_ prefix and a full digest.
    """
    return "job_" + job.value.hex()


def status(job: model.Job, state: State, *, waiting: bool = False) -> Success | Failure:
    """Project a job state, for example status(job, State.FAILED).

    Returns
    -------
    Success | Failure
        Plain retrieval succeeds even when the underlying job failed.
    """
    name = identity(job.job)
    if waiting and state in _OUTCOMES:
        return Failure(*_OUTCOMES[state], job_id=name)
    return Success(
        {"state": state.value},
        job_id=name,
        environment_id="env_" + job.environment.value.hex(),
        summary=f"{name} {state.value}",
    )


def get(
    store: ledger.LedgerReader, job: model.Job, request: Request
) -> Success | Failure:
    """Wait independently, for example jobs get JOB --wait-timeout 60s.

    Returns
    -------
    Success | Failure
        A retrieval, terminal result or observer-only deadline expiry.
    """
    timeout = duration(request, "wait_timeout")
    if isinstance(timeout, Failure):
        return timeout
    waiting = bool(request.values.get("wait")) or timeout is not None
    while True:
        seconds = timeout if timeout is not None else (30.0 if waiting else None)
        current = observe(store, job.job, wait=seconds)
        if current is not None:
            return status(job, current, waiting=waiting)
        if timeout is not None:
            return Failure(
                Exit.DEADLINE,
                "WAIT_TIMEOUT",
                "Observer deadline expired.",
                job_id=identity(job.job),
                retryable=True,
            )
