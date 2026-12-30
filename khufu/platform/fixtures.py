"""Bind local service projections to one immutable estate bundle."""

import dataclasses as dc
import json
import re
import typing as typ
from hashlib import sha256

if typ.TYPE_CHECKING:
    from khufu.platform.lock import PlatformLock

_LABEL = re.compile(r"[a-z](?:[a-z0-9-]*[a-z0-9])?")
_INVALID = "INVALID_FIXTURE"


@dc.dataclass(frozen=True, slots=True)
class Target:
    """Reserve enough label space for operator-generated service names."""

    application: str
    namespace: str

    def __post_init__(self) -> None:
        """Reject ambiguous names, for example an underscore in an app label.

        Raises
        ------
        ValueError
            If a derived label could exceed the DNS size bound.
        """
        for name, limit in ((self.application, 50), (self.namespace, 63)):
            label = name if isinstance(name, str) else ""
            if len(label) > limit or not _LABEL.fullmatch(label):
                msg = "INVALID_FIXTURE_TARGET"
                raise ValueError(msg)


def fixture(
    lock: PlatformLock, source: bytes, operator: str, identity: str
) -> dict[str, typ.Any]:
    """Recover a verified template, for example the CNPG Cluster.

    Returns
    -------
    dict[str, Any]
        An independent decoded resource for local projection.

    Raises
    ------
    ValueError
        If fixture bytes or resource identity disagree with the lock.
    """
    fields = json.loads(lock.encoding)
    pins = fields["fixtures"]
    if sha256(source).hexdigest() != pins["sha256"]:
        raise ValueError(_INVALID)
    try:
        bundle = json.loads(source)
        item = bundle[operator]
        resource = item["resource"]
        budget = resource["spec"]["resources"]
        matches = (
            bundle["$id"] == pins["bundle_id"],
            item["operator"]["version"] == fields["charts"][operator]["version"],
            identity in fields["schemas"],
            resource["apiVersion"] + "/" + resource["kind"] == identity,
            isinstance(budget, dict),
            bool(budget),
        )
    except KeyError, TypeError, ValueError:
        raise ValueError(_INVALID) from None
    if not all(matches):
        raise ValueError(_INVALID)
    return resource


def encode_resource(
    template: dict[str, typ.Any], target: Target, name: str, spec: dict[str, object]
) -> bytes:
    """Combine the admitted identity with explicit local metadata and spec.

    Returns
    -------
    bytes
        Canonical JSON, for example a namespaced Cluster without production labels.
    """
    resource = {
        "apiVersion": template["apiVersion"],
        "kind": template["kind"],
        "metadata": {"name": name, "namespace": target.namespace},
        "spec": spec,
    }
    return json.dumps(resource, sort_keys=True, separators=(",", ":")).encode()
