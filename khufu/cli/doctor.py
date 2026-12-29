"""Render preflight findings through the shared diagnostic redactor.

Redact application.doctor Report fields with application.diagnostics.
"""

import dataclasses as dc
import json
import typing as typ

from khufu.application.diagnostics import Event, serialize
from khufu.schemas.envelope import Exit, Failure, Success

if typ.TYPE_CHECKING:
    from khufu.application.doctor import Report


def response(outcome: Report) -> Success | Failure:
    """Map classified observations to the public wire contract.

    Returns
    -------
    Success | Failure
        For example, missing tools yield one exit-three response.
    """
    event = Event(
        "doctor", {"findings": [dc.asdict(check) for check in outcome.findings]}
    )
    report = json.loads(serialize(event))["fields"]
    summary = "\n".join(
        f"{f['code']} ({f['status']}): {f['observed']}. "
        f"Expected {f['supported']}. {f['remedy']}"
        for f in report["findings"]
    )
    if outcome.failed:
        observed = "; ".join(f"{f['code']}={f['observed']}" for f in report["findings"])
        return Failure(
            Exit.HOST_PREREQUISITE, "HOST_PREREQUISITE", summary, received=observed
        )
    return Success(report, summary=summary)
