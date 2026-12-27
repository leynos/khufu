"""Apply the shared doctor decision before submission and under worker locks."""

import typing as typ

from khufu.application.doctor import diagnose
from khufu.domain.environment import Creation, InvalidEnvironmentError, freeze
from khufu.schemas.envelope import Exit, Failure

if typ.TYPE_CHECKING:
    from khufu.domain.preflight import Readings


# Doctor can report raw observations as warnings. A mutation requires
# positive evidence for the Boolean predicates supplied by host inspection.
_REQUIRED = (
    "PLATFORM",
    "ROOTLESS_USER",
    "SUBUID",
    "SUBGID",
    "PODMAN_LOCAL",
    "PODMAN_ROOTLESS",
    "PODMAN_CGROUP",
    "STORAGE",
    "CGROUP_V2",
    "DELEGATION",
    "DELEGATED_CONTROLLERS",
    "USER_MANAGER_RUNNING",
    "USER_MANAGER",
    "IP_FORWARD",
    "NETWORK",
    "PODMAN",
    "KIND",
    "KUBECTL",
    "HELM",
    "XDG_RUNTIME",
    "XDG_STATE",
    "XDG_CACHE",
)


def admit(name: str, readings: Readings, platform: str) -> Creation | Failure:
    """Freeze the single supported topology only after doctor accepts the host.

    Returns
    -------
    Creation | Failure
        For example, disabled forwarding returns the original exit-three report.
    """
    report = diagnose(readings)
    if isinstance(report, Failure):
        return report
    for prerequisite in _REQUIRED:
        if readings.get(prerequisite) is not True:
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
