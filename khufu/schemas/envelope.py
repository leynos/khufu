"""Define the version 1.0 outer wire contract and shell exit classifications.

The CLI protocol uses encode to validate and serialize public Success and
Failure outcomes before writing a response. Protocol tests exercise these
records independently of command dispatch to catch schema and exit drift.
"""

import dataclasses as dc
import enum
import json
import typing as typ

VERSION = "1.0"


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
    """A completed result or an explicit submission acknowledgement.

    Parameters
    ----------
    result : dict[str, object]
        Public operation payload.
    status : str
        Completion or acceptance status.
    job_id : str, optional
        Associated job identifier.
    environment_id : str, optional
        Associated environment identifier.
    artifacts : tuple[str, ...]
        Public artefact references.
    warnings : tuple[str, ...]
        Safe warnings for this request.
    truncated : bool
        Whether more records remain.
    next_cursor : str, optional
        Opaque token for the next page.
    summary : str
        Terminal-only description.
    """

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
    """A classified failure containing only fields suitable for publication.

    Parameters
    ----------
    exit : Exit
        Non-zero shell classification.
    code : str
        Stable machine-readable diagnostic.
    message : str
        Safe human-readable explanation.
    field : str, optional
        Public field associated with the error.
    received : str, optional
        Safe description of the supplied value.
    allowed : tuple[str, ...]
        Accepted public values.
    retryable : bool
        Whether retrying may resolve the problem.
    job_id : str, optional
        Associated job identifier.
    step : str, optional
        Failed operation step.
    suggested_argv : tuple[str, ...]
        Safe command tokens for a follow-up action.
    """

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


def _strings(*groups: tuple[str, ...]) -> bool:
    """Check immutable sequences before JSON can coerce their contents.

    Returns
    -------
    bool
        True for tuples containing only strings.
    """
    return all(
        isinstance(group, tuple) and all(isinstance(value, str) for value in group)
        for group in groups
    )


def _optional(*values: str | None) -> bool:
    """Check nullable text values such as a cursor or job identifier.

    Returns
    -------
    bool
        True for strings and absent values.
    """
    return all(value is None or isinstance(value, str) for value in values)


def _valid(outcome: Success | Failure) -> bool:
    """Validate the outer response without interpreting the payload.

    Returns
    -------
    bool
        True when all fields conform to the public wire types.
    """
    match outcome:
        case Failure():
            return all((
                _strings(
                    (outcome.code, outcome.message),
                    outcome.allowed,
                    outcome.suggested_argv,
                ),
                isinstance(outcome.retryable, bool),
                _optional(
                    outcome.field, outcome.received, outcome.job_id, outcome.step
                ),
            ))
        case Success(result=dict()):
            return all((
                isinstance(outcome.status, str)
                and outcome.status in {"succeeded", "accepted"},
                isinstance(outcome.truncated, bool),
                isinstance(outcome.summary, str),
                all(isinstance(key, str) for key in outcome.result),
                _strings(outcome.artifacts, outcome.warnings),
                _optional(outcome.job_id, outcome.environment_id, outcome.next_cursor),
            ))
        case _:
            return False


def encode(outcome: Success | Failure, *, command: str, request_id: str) -> str:
    """Encode a complete record before committing a single byte to a stream.

    For example, encode(Success({}), command="doctor", request_id="r")
    includes a null next_cursor and an empty result.

    Parameters
    ----------
    outcome : Success or Failure
        Public record to validate and serialize.
    command : str
        Canonical command name for successful responses.
    request_id : str
        Opaque correlation identifier for successful responses.

    Returns
    -------
    str
        Compact ASCII-safe JSON without a line terminator.

    Raises
    ------
    ValueError
        If an outer field has an invalid value or type.
    """
    if not _valid(outcome) or not _strings((command, request_id)):
        msg = "Invalid response envelope"
        raise ValueError(msg)
    record: dict[str, object] = {"schema_version": VERSION}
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


def _record(properties: dict[str, object], *optional: str) -> dict[str, object]:
    """Describe one closed object variant.

    Returns
    -------
    dict[str,object]
        An object schema requiring all fields except optional identifiers.
    """
    return {
        "type": "object",
        "properties": properties,
        "required": sorted(properties.keys() - set(optional)),
        "additionalProperties": False,
    }


def response_schema() -> dict[str, object]:
    """Describe the shared wire contract without inventing operation results.

    Returns
    -------
    dict[str,object]
        For example, an accepted job has a result object and optional job ID.
    """
    version = {"const": VERSION}
    text = {"type": "string"}
    nullable = {"type": ["string", "null"]}
    boolean = {"type": "boolean"}
    strings = {"type": "array", "items": text}
    success = _record(
        {
            "schema_version": version,
            "status": {"enum": ["succeeded", "accepted"]},
            "command": text,
            "request_id": text,
            "result": {"type": "object"},
            "artifacts": strings,
            "warnings": strings,
            "truncated": boolean,
            "next_cursor": nullable,
            "job_id": text,
            "environment_id": text,
        },
        "job_id",
        "environment_id",
    )
    error = _record(
        {
            "code": text,
            "message": text,
            "field": nullable,
            "received": nullable,
            "allowed": strings,
            "retryable": boolean,
            "suggested_argv": strings,
            "job_id": text,
            "step": text,
        },
        "job_id",
        "step",
    )
    failure = _record({
        "schema_version": version,
        "status": {"const": "error"},
        "error": error,
    })
    return {"oneOf": [success, failure]}
