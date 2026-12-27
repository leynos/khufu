"""Version 1.0 outer records for public, already sanitized operation data."""

import dataclasses as dc
import enum
import json
import typing as typ


class Exit(enum.IntEnum):
    """Shell classifications from design table 4, independent of error codes."""

    SUCCESS = 0
    INVALID_INPUT = 2
    HOST_PREREQUISITE = 3
    MISSING_RESOURCE = 4
    CONFLICT = 5
    POLICY_REFUSAL = 6
    EXECUTION_FAILURE = 7
    VALIDATION_FAILED = 8
    DEADLINE = 9
    INDETERMINATE = 10
    INTERNAL = 70
    CLIENT_INTERRUPTED = 130


@dc.dataclass(frozen=True, slots=True)
class Success:
    """A completed result or an explicit submission acknowledgement."""

    result: dict[str, object]
    _: dc.KW_ONLY
    status: typ.Literal["succeeded", "accepted"] = "succeeded"
    job_id: str | None = None
    environment_id: str | None = None
    artifacts: tuple[str, ...] = ()
    warnings: tuple[str, ...] = ()
    truncated: bool = False
    next_cursor: str | None = None
    summary: str = ""


@dc.dataclass(frozen=True, slots=True)
class Failure:
    """A classified failure containing only fields suitable for publication."""

    exit: Exit
    code: str
    message: str
    _: dc.KW_ONLY
    field: str | None = None
    received: str | None = None
    allowed: tuple[str, ...] = ()
    retryable: bool = False
    job_id: str | None = None
    step: str | None = None
    suggested_argv: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        """Prevent errors from reporting shell success.

        Raises
        ------
        ValueError
            For a missing or invalid error classification.
        """
        if not isinstance(self.exit, Exit) or self.exit is Exit.SUCCESS:
            msg = "Expected an error exit"
            raise ValueError(msg)


def _identity(**items: str | None) -> dict[str, str]:
    """Omit identifiers when a request has no corresponding resource.

    Returns
    -------
    dict[str, str]
        Applicable identifiers.
    """
    return {key: value for key, value in items.items() if value is not None}


def encode(outcome: Success | Failure, *, command: str, request_id: str) -> str:
    """Encode a complete record before committing a single byte to a stream.

    For example, encode(Success({}), command="doctor", request_id="r")
    includes a null next_cursor and an empty result.

    Returns
    -------
    str
        Compact ASCII-safe JSON without a line terminator.
    """
    record: dict[str, object] = {"schema_version": "1.0"}
    if isinstance(outcome, Failure):
        record["status"] = "error"
        record["error"] = {
            "code": outcome.code,
            "message": outcome.message,
            "field": outcome.field,
            "received": outcome.received,
            "allowed": outcome.allowed,
            "retryable": outcome.retryable,
            "suggested_argv": outcome.suggested_argv,
            **_identity(job_id=outcome.job_id, step=outcome.step),
        }
    else:
        record.update(
            command=command,
            request_id=request_id,
            status=outcome.status,
            result=outcome.result,
            artifacts=outcome.artifacts,
            warnings=outcome.warnings,
            truncated=outcome.truncated,
            next_cursor=outcome.next_cursor,
            **_identity(job_id=outcome.job_id, environment_id=outcome.environment_id),
        )
    return json.dumps(record, allow_nan=False, separators=(",", ":"))
