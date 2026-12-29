"""Typed manager samples for worker control and observation tests."""

from khufu.domain import supervision as svc

ABSENT_SERVICE = svc.Observation(
    svc.Load.ABSENT, svc.Activity.IDLE, svc.Outcome.SUCCESS, ""
)


def active_service(invocation: str) -> svc.Observation:
    """Supply a typed active service observation for a controlled invocation.

    Returns
    -------
    svc.Observation
        A loaded, running service with the supplied manager identity.
    """
    return svc.Observation(
        svc.Load.PRESENT, svc.Activity.RUNNING, svc.Outcome.SUCCESS, invocation
    )
