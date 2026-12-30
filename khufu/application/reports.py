"""Route one completed report to a bounded response or private export."""

import json
import typing as typ

from khufu.domain.ledger import Digest
from khufu.ports.profiles import IndeterminateWriteError, UnsafeStorageError
from khufu.schemas import bounds, envelope

if typ.TYPE_CHECKING:
    import collections.abc as cabc

    from khufu.domain.reports import Report


def deliver(
    report: Report, destination: str, write: cabc.Callable[[str, bytes], None]
) -> envelope.Success | envelope.Failure:
    """Select a delivery scheme without accepting paths from report data.

    Returns
    -------
    envelope.Success | envelope.Failure
        For example, file:result.json returns the exported digest and length.
    """
    if destination == "stdout":
        reply = envelope.Success(json.loads(report.canonical))
        document = envelope.encode(
            reply, command="report get", request_id="req_" + "0" * 16
        )
        return (
            reply
            if bounds.wire_size(document) <= bounds.WIRE_LIMIT
            else bounds.TOO_LARGE
        )
    path = destination.removeprefix("file:")
    if path == destination or not path:
        return envelope.Failure(
            envelope.Exit.INVALID_INPUT,
            "INVALID_DELIVERY",
            "Expected stdout or file:<path>.",
            allowed=("stdout", "file"),
        )
    payload = report.junit() if path.endswith(".xml") else report.canonical
    try:
        write(path, payload)
    except IndeterminateWriteError:
        return envelope.Failure(
            envelope.Exit.INDETERMINATE, "REPORT_UNCERTAIN", "Verify the export."
        )
    except UnsafeStorageError:
        return envelope.Failure(
            envelope.Exit.POLICY_REFUSAL, "UNSAFE_EXPORT", "Unsafe report destination."
        )
    except OSError:
        return envelope.Failure(
            envelope.Exit.EXECUTION_FAILURE, "EXPORT_FAILED", "Report export failed."
        )
    return envelope.Success({
        "sha256": Digest.of(payload).value.hex(),
        "bytes": len(payload),
    })
