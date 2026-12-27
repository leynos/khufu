"""Apply the shared doctor decision before submission and under worker locks.

admit converts failed host observations into bounded refusals. It passes
supported observations to the domain to freeze a reproducible request for
later comparison. It never schedules a job or executes a host command.
"""

import typing as typ

from khufu.application.doctor import diagnose
from khufu.domain.environment import Creation, InvalidEnvironmentError, freeze
from khufu.domain.preflight import unconfirmed
from khufu.schemas.envelope import Exit, Failure

if typ.TYPE_CHECKING:
    from khufu.domain.preflight import Readings


def admit(name: str, readings: Readings, platform: str) -> Creation | Failure:
    """Freeze the single supported topology only after doctor accepts the host.

    Returns
    -------
    Creation | Failure
        For example, disabled forwarding returns the original exit-three report.
    """
    report = diagnose(readings)
    if report.failed:
        failed = (f.code for f in report.findings if f.status == "failed")
        return Failure(Exit.HOST_PREREQUISITE, "HOST_PREREQUISITE", ", ".join(failed))
    if prerequisite := unconfirmed(readings):
        return Failure(
            Exit.HOST_PREREQUISITE,
            "HOST_PREREQUISITE",
            f"Doctor did not confirm {prerequisite}.",
        )
    try:
        return freeze(name, readings, platform)
    except InvalidEnvironmentError:
        return Failure(
            Exit.INVALID_INPUT, "INVALID_ENVIRONMENT", "Invalid environment identifier."
        )
    except ValueError:
        return Failure(
            Exit.HOST_PREREQUISITE,
            "UNSUPPORTED_CREATION_PLATFORM",
            "Check installed tool versions against the creation candidate.",
        )
