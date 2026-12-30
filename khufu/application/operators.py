"""Coordinate one environment's operator prerequisites under its worker lock."""

import json
import typing as typ

from khufu.domain.operators import Operator, Source

if typ.TYPE_CHECKING:
    from khufu.platform.lock import PlatformLock
    from khufu.ports.operators import OperatorInstaller


def _pins(lock: PlatformLock) -> tuple[Operator, ...]:
    """Project both operators from the validated canonical inventory.

    For example, the CNPG chart requires the Cluster schema.

    Returns
    -------
    tuple[Operator, ...]
        The complete platform pair in installation order.
    """
    fields = json.loads(lock.encoding)
    pins = []
    for name, gvk in (
        ("cnpg", "postgresql.cnpg.io/v1/Cluster"),
        ("valkey", "hyperspike.io/v1/Valkey"),
    ):
        image = fields["images"][f"{name}_controller"]
        chart = fields["charts"][name]
        schema = fields["schemas"][gvk]
        pins.append(
            Operator(
                name,
                chart["sha256"],
                f"{image['image']}@sha256:{image['sha256']}",
                gvk,
                schema["sha256"],
                Source(chart["repository"], chart["revision"]),
                chart["version"],
                Source(schema["repository"], schema["revision"]),
            )
        )
    return tuple(pins)


def _missing(
    pins: tuple[Operator, ...], installer: OperatorInstaller
) -> list[Operator]:
    """Observe the pair before permitting any installation.

    For example, Valkey drift blocks a missing CNPG installation.

    Returns
    -------
    list[Operator]
        Completely absent operators if all present siblings are ready.
    """
    observations = [(pin, installer.observe(pin)) for pin in pins]
    missing = []
    for pin, observation in observations:
        if observation is None:
            missing.append(pin)
        else:
            observation.require_ready(pin)
    return missing


def reconcile_operators(lock: PlatformLock, installer: OperatorInstaller) -> None:
    """Reconcile a previously qualified inventory before custom resources.

    For example, retry after interruption with the same environment lock
    and a freshly authenticated installer. Propagate observation failures.

    Raises
    ------
    ValueError
        If either installation is absent after installation or fails admission.
    """
    pins = _pins(lock)
    missing = _missing(pins, installer)
    for pin in missing:
        installer.install(pin)
    if missing and _missing(pins, installer):
        msg = "OPERATOR_NOT_READY"
        raise ValueError(msg)
