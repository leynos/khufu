"""Build the bounded public host report from typed evidence.

Project domain.preflight findings into reports for console and cli.doctor.
"""

import dataclasses as dc
import typing as typ

from khufu.domain.preflight import Finding, assess

if typ.TYPE_CHECKING:
    from khufu.domain.preflight import Readings


@dc.dataclass(frozen=True, slots=True)
class Report:
    """Ordered findings with the admission decision shared by worker and CLI."""

    findings: tuple[Finding, ...]
    failed: bool


def diagnose(readings: Readings) -> Report:
    """Evaluate host evidence independently of transport and output mode.

    Returns
    -------
    Report
        For example, an absent required tool yields a failed finding.
    """
    findings = assess(readings)
    return Report(findings, any(item.status == "failed" for item in findings))
