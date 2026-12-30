"""Render the small-profile CNPG resource without production credentials."""

import dataclasses as dc
import json
import typing as typ

from khufu.platform.fixtures import fixture

if typ.TYPE_CHECKING:
    from khufu.platform.fixtures import Target
    from khufu.platform.lock import PlatformLock


@dc.dataclass(frozen=True, slots=True)
class Database:
    """Pair a canonical resource with application-only binding coordinates."""

    resource: bytes
    secret: str
    service: str
    exclusions: tuple[str, ...] = ("HA", "failover", "backups", "restore")


def render_cnpg(lock: PlatformLock, source: bytes, target: Target) -> Database:
    """Request a database, for example episodic-pg in the local namespace.

    Returns
    -------
    Database
        Isolated bootstrap and managed Secret and service names.
    """
    template = fixture(lock, source, "cnpg", "postgresql.cnpg.io/v1/Cluster")
    image = json.loads(lock.encoding)["images"]["postgresql"]
    name = f"{target.application}-pg"
    suffix = target.application.replace("-", "_")
    resource = {
        "apiVersion": template["apiVersion"],
        "kind": template["kind"],
        "metadata": {"name": name, "namespace": target.namespace},
        "spec": {
            "instances": 1,
            "resources": template["spec"]["resources"],
            "enableSuperuserAccess": False,
            "imageName": f"{image['image']}@sha256:{image['sha256']}",
            "storage": {"size": "1Gi"},
            "bootstrap": {
                "initdb": {"database": f"db_{suffix}", "owner": f"user_{suffix}"}
            },
        },
    }
    encoded = json.dumps(resource, sort_keys=True, separators=(",", ":")).encode()
    return Database(encoded, f"{name}-app", f"{name}-rw.{target.namespace}.svc")
