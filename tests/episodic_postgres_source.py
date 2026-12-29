"""Manual source witness for the pinned Episodic bootstrap.

Run this module explicitly with SOURCE pointing at the exact Git archive.
The caller supplies the pinned consumer checkout, never credentials.
"""

import hashlib
import importlib.util
import os
import urllib.parse
import uuid
from pathlib import Path

import pytest
import yaml

from tests.episodic_bootstrap import FACTS, Preview, bootstrap
from tests.episodic_startup import Claim, Scope, Startup


def _private_check(payload: bytes) -> bool:
    """Check the private input without returning credentials to pytest.

    Returns
    -------
    bool
        Whether the application and database share the same private material.
    """
    secret, service, workload = yaml.safe_load_all(payload)
    data = secret["stringData"]
    url = urllib.parse.urlsplit(data["database-url"])
    public = yaml.safe_dump_all((service, workload))
    pod = workload["spec"]["template"]["spec"]
    env = pod["containers"][0]["env"]
    (reference,) = [item for item in env if item["name"] == "POSTGRES_PASSWORD"]
    return all((
        data["password"] == urllib.parse.unquote(url.password or ""),
        all(value and value not in public for value in data.values()),
        reference.get("valueFrom")
        == {"secretKeyRef": {"name": "episodic-local", "key": "password"}},
        "value" not in reference,
        all(
            resource["metadata"]["labels"]["khufu.test/owner"]
            == secret["metadata"]["namespace"]
            for resource in (secret, service, workload)
        ),
    ))


def test_pinned_bootstrap(tmp_path: Path) -> None:
    """Exercise the locked consumer renderers without a cluster or file sink."""
    source = Path(os.environ["SOURCE"]) / "scripts/local_k8s/manifests.py"
    if hashlib.sha256(source.read_bytes()).hexdigest() != FACTS["manifest_sha256"]:
        pytest.fail("Source drift")
    spec = importlib.util.spec_from_file_location("episodic_manifests", source)
    if spec is None or spec.loader is None:
        pytest.fail("Missing renderer")
    consumer = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(consumer)
    scope = Scope("cluster", "ns-uid", f"extraction-{uuid.uuid4().hex}")
    run = Startup(tmp_path / "receipt.db", scope)
    documents: list[bytes] = []

    def inspect(payload: bytes) -> Claim:
        """Acknowledge one object without persisting its manifest.

        Returns
        -------
        Claim
            Synthetic response scoped to this source witness.
        """
        documents.append(payload)
        kind = yaml.safe_load(payload)["kind"]
        return Claim(scope, kind, f"uid-{kind}")

    def wrong_image(preview: Preview) -> str:
        """Change only the container image.

        Returns
        -------
        str
            A private, deliberately invalid consumer manifest.
        """
        raw = consumer.local_postgres_manifest(preview)
        return raw.replace("postgres:16-alpine", "postgres:other")

    # Do not let a parser exception or traceback expose private renderer locals.
    accepted = False
    rejected = False
    try:
        receipt = bootstrap(
            consumer.local_postgres_manifest, consumer.secret_manifest, run, inspect
        )
        accepted = receipt.complete() and _private_check(b"---\n".join(documents))
        documents.clear()
        bootstrap(wrong_image, consumer.secret_manifest, run, inspect)
    except ValueError as error:
        rejected = str(error) == "Unexpected Episodic bootstrap"
    except KeyError, TypeError, IndexError, AttributeError, yaml.YAMLError:
        pytest.fail("Invalid private bootstrap", pytrace=False)
    if not all((accepted, rejected, not documents)):
        pytest.fail("Invalid material or unexpected delivery", pytrace=False)
