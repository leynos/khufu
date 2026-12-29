"""Private in-memory adapter to the pinned Episodic bootstrap for task 2.3.4.

Supply the consumer's original local Postgres and Secret renderers. Only the
test-owned stdin sink receives credentials. Remove with the extraction harness.
"""

import dataclasses as dc
import secrets
import tomllib
import typing as typ
import urllib.parse
from functools import partial
from pathlib import Path

import yaml

from tests.episodic_postgres import KEY, REFERENCE

if typ.TYPE_CHECKING:
    import collections.abc as cabc

    from tests.episodic_postgres import Ownership
    from tests.episodic_startup import Claim, Startup


FACTS = tomllib.loads(
    (Path(__file__).parent / "fixtures/episodic/bootstrap.toml").read_text(
        encoding="utf-8"
    )
)
_PORT = 5432


@dc.dataclass(frozen=True, slots=True)
class Preview:
    """Supply the local fields read by the two pinned manifest functions."""

    namespace: str
    database_url: str = dc.field(repr=False)
    api_bearer_token: str = dc.field(repr=False)
    secret_name: str = REFERENCE
    openai_api_key: None = None


def _container(pod: dict[str, typ.Any], preview: Preview) -> bool:
    """Verify the consumer initialization and move its literal into the Secret.

    Returns
    -------
    bool
        Whether the probe, image, mount and decoded parameters matched.
    """
    (container,) = pod["containers"]
    env = {item["name"]: item for item in container["env"]}
    password = env["POSTGRES_PASSWORD"]
    value = password.pop("value")
    password["valueFrom"] = {"secretKeyRef": {"name": REFERENCE, "key": "password"}}
    parsed = urllib.parse.urlsplit(preview.database_url)
    return all((
        container["image"] == "postgres:16-alpine",
        env["POSTGRES_USER"]["value"] == "episodic",
        env["POSTGRES_DB"]["value"] == "episodic",
        value == urllib.parse.unquote(parsed.password or ""),
        env["PGDATA"]["value"] == FACTS["data_mount"] + "/pgdata",
        container["readinessProbe"]
        == {
            "exec": {"command": ["pg_isready", "-U", "episodic", "-d", "episodic"]},
            "initialDelaySeconds": 5,
            "periodSeconds": 5,
            "timeoutSeconds": 3,
        },
        container["volumeMounts"]
        == [{"name": "postgres-data", "mountPath": FACTS["data_mount"]}],
        pod["volumes"] == [{"name": "postgres-data", "emptyDir": {}}],
    ))


def bootstrap(
    postgres: cabc.Callable[[Preview], str],
    secret: cabc.Callable[[Preview], str],
    run: Startup,
    send: cabc.Callable[[bytes], Claim],
) -> Ownership:
    """Send only verified bootstrap objects over one test-owned private channel.

    Returns
    -------
    Ownership
        Completed receipt after all three individual acknowledgements.

    Raises
    ------
    ValueError
        On an unexpected consumer manifest, with no supplied values.
    """
    password = secrets.token_urlsafe(32) + "@/"
    encoded = urllib.parse.quote(password, safe="")
    preview = Preview(
        run.scope.owner,
        f"postgresql://episodic:{encoded}@postgres:5432/episodic",
        secrets.token_urlsafe(32),
    )
    service, workload = yaml.safe_load_all(postgres(preview))
    credentials = yaml.safe_load(secret(preview))
    resources = (credentials, service, workload)
    spec = workload["spec"]
    valid = (
        [item["kind"] for item in resources] == ["Secret", "Service", "StatefulSet"],
        [item["metadata"]["name"] for item in resources]
        == [preview.secret_name, "postgres", "postgres"],
        all(item["metadata"]["namespace"] == preview.namespace for item in resources),
        preview.openai_api_key is None,
        credentials["stringData"]
        == {KEY: preview.database_url, "api-bearer-token": preview.api_bearer_token},
        service["spec"]["ports"][0]["port"] == _PORT,
        spec["serviceName"] == "postgres",
        spec["replicas"] == 1,
        _container(spec["template"]["spec"], preview),
    )
    if not all(valid):
        msg = "Unexpected Episodic bootstrap"
        raise ValueError(msg)
    credentials["stringData"]["password"] = password
    for item in resources:
        item["metadata"].setdefault("labels", {})["khufu.test/owner"] = (
            preview.namespace
        )
        run.create(item["kind"], partial(send, yaml.safe_dump(item).encode()))
    return run.ownership()
