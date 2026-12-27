"""Build the bounded public host report from typed evidence."""

import dataclasses as dc
import json
import typing as typ

from khufu.application.diagnostics import Event, serialize
from khufu.domain.preflight import assess
from khufu.schemas.envelope import Exit, Failure, Success

if typ.TYPE_CHECKING:
    from khufu.domain.preflight import Readings


def diagnose(readings: Readings) -> Success | Failure:
    """Classify every check and publish only pre-handler sanitized fields.

    Returns
    -------
    Success | Failure
        For example, missing tools yield one exit-three response.
    """
    checks = assess(readings)
    event = Event("doctor", {"findings": [dc.asdict(check) for check in checks]})
    report = json.loads(serialize(event))["fields"]
    summary = "\n".join(
        f"{f['code']} ({f['status']}): {f['observed']}. "
        f"Expected {f['supported']}. {f['remedy']}"
        for f in report["findings"]
    )
    if any(f.status == "failed" for f in checks):
        observed = "; ".join(f"{f['code']}={f['observed']}" for f in report["findings"])
        return Failure(
            Exit.HOST_PREREQUISITE, "HOST_PREREQUISITE", summary, received=observed
        )
    return Success(report, summary=summary)
