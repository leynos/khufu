"""Select optional ingress from the same lock as the platform operators."""

import json
import typing as typ

from khufu.domain.ingress import Ingress, hosts

if typ.TYPE_CHECKING:
    from khufu.platform.lock import PlatformLock


def plan_ingress(
    lock: PlatformLock, scope: str, applications: tuple[str, ...], *, requested: bool
) -> Ingress | typ.Literal["not_requested"]:
    """Project a frozen route plan from a validated candidate inventory.

    Returns
    -------
    Ingress | Literal["not_requested"]
        Disabled requests produce coverage without routes.

    Raises
    ------
    ValueError
        For example, a lock without Traefik cannot support routing.
    """
    if not requested:
        return "not_requested"
    pin = json.loads(lock.encoding).get("traefik")
    if pin is None:
        msg = "Missing Traefik pin"
        raise ValueError(msg)
    image = pin["image"]
    return Ingress(
        pin["chart"]["sha256"],
        f"{image['image']}@sha256:{image['sha256']}",
        hosts(scope, applications),
    )
