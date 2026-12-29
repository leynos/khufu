"""Private observations captured at the serialized sink boundary."""

import json
import typing as typ

if typ.TYPE_CHECKING:
    from unittest import mock


def check_event(sink: mock.Mock, reason: str, operation: str, state: str) -> None:
    """Compare every field, including the fixed message and job-local ordinal.

    Raises
    ------
    AssertionError
        If the observation differs or includes any additional field.
    """
    sink.emit.assert_called_once()
    (message,) = sink.emit.call_args.args
    ordinal = 2 if reason == "FINALIZER_STALE" else 1
    expected = {
        "reason": reason,
        "operation": operation,
        "state": state,
        "attempt": ordinal,
    }
    if json.loads(message) != {"message": "supervision", "fields": expected}:
        message = "Unexpected or unbounded diagnostic"
        raise AssertionError(message)
