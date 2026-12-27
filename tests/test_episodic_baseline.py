"""Protect the observed Episodic preview workflow against evidence loss."""

import re
import tomllib
from pathlib import Path

import pytest

RECORD = Path(__file__).parent / "fixtures" / "baseline" / "episodic" / "preview.toml"


def _verify_record(source: str) -> None:
    """Check the replay witness, e.g. reject a deployment before migration."""
    record = tomllib.loads(source)
    run = record["run"]
    instructions = {
        "preflight": "podman info",
        "build": "podman build",
        "pull": 'podman pull "$node"',
        "verify_node": 'grep -Fx -- "$expected" || exit 1',
        "create": "kind create cluster",
        "identify": "kubectl get ns kube-system",
        "save": "podman save",
        "load": "kind load image-archive",
        "namespace": "kubectl create namespace episodic",
        "bootstrap": "secret_manifest(config)",
        "database": "local_postgres_manifest(config)",
        "migrate": ".venv/bin/alembic upgrade head",
        "deploy": "upgrade --install episodic",
        "write": "tempfile.TemporaryFile",
        "health": "GET /health/live",
        "create_profile": "POST /v1/series-profiles",
        "list": "GET /v1/series-profiles",
        "repeat": "uv run --locked alembic upgrade head",
        "persist": "Repeat the authenticated GET",
        "verify": "Recheck the original node",
        "delete": "kind delete cluster",
        "absence": "podman container exists",
    }
    assert run["order"] == list(instructions), "Unsafe replay order"
    for step, marker in instructions.items():
        assert marker in run[step], f"Wrong instructions for {step}"
    build = record["build"]
    assert build["config"] == build["archive_config"] == build["loaded_config"], (
        "Image changed"
    )
    assert build["loaded_manifest"] == build["running_manifest"], (
        "Running manifest changed"
    )
    deployment = record["deployment"]
    for revision in (
        record["application"],
        record["comparison"],
        record["khufu"],
        deployment["migration_revision"],
    ):
        assert re.fullmatch(r"[0-9a-f]{40}", revision), "Missing revision"
    for digest in (
        build["runtime_base_digest"],
        build["dockerfile"],
        build["lock"],
        build["project"],
        build["config"],
        build["running_manifest"],
        deployment["values"],
        deployment["postgres_manifest"],
        deployment["migration_sha256"],
        record["cluster"]["node"].partition("@sha256:")[2],
    ):
        assert re.fullmatch(r"[0-9a-f]{64}", digest), "Missing digest"
    operation = record["operation"]
    assert operation["live_status"] == operation["ready_status"] == 200, "Health failed"
    assert operation["create_status"] == 201, "Creation failed"
    assert operation["list_status"] == operation["repeat_list_status"] == 200, (
        "Listing failed"
    )
    assert operation["created_id_listed"] is True, "Missing created profile"
    assert operation["same_id_after_upgrade"] is True, "Lost profile"
    teardown = record["teardown"]
    assert teardown["delete_exit"] == 0, "Deletion failed"
    assert teardown["container_exists_exit"] == 1, "Unexpected node status"
    assert teardown["cluster_absent"] is True, "Cluster still present"


def test_preview_preserves_application_operation() -> None:
    """Require the profile to survive a repeated migration before teardown."""
    _verify_record(RECORD.read_text(encoding="utf-8"))


@pytest.mark.parametrize(
    ("before", "after", "reason"),
    [
        ('"migrate", "deploy"', '"deploy", "migrate"', "Unsafe replay order"),
        ("podman pull", "echo", "Wrong instructions for pull"),
        ("grep -Fx", "echo", "Wrong instructions for verify_node"),
        ('"verify_node", "create"', '"create", "verify_node"', "Unsafe replay order"),
        ("@sha256:", "@", "Missing digest"),
        (
            "created_id_listed = true",
            "created_id_listed = false",
            "Missing created profile",
        ),
        (
            "same_id_after_upgrade = true",
            "same_id_after_upgrade = false",
            "Lost profile",
        ),
        ("cluster_absent = true", "cluster_absent = false", "Cluster still present"),
    ],
)
def test_incomplete_witness_is_rejected(before: str, after: str, reason: str) -> None:
    """Prove that a healthy preview cannot mask missing evidence."""
    source = RECORD.read_text(encoding="utf-8")
    assert source.count(before) == 1, "Negative control not unique"
    with pytest.raises(AssertionError, match=reason):
        _verify_record(source.replace(before, after))


def test_swapped_instructions_are_rejected() -> None:
    """Keep ordered labels intact while swapping their executable recipes."""
    source = RECORD.read_text(encoding="utf-8")
    swapped = (
        source
        .replace("migrate =", "placeholder =")
        .replace("deploy =", "migrate =")
        .replace("placeholder =", "deploy =")
    )
    with pytest.raises(AssertionError, match="Wrong instructions for migrate"):
        _verify_record(swapped)


def test_running_manifest_must_match_import() -> None:
    """A syntactically valid but unrelated manifest cannot prove image use."""
    source = RECORD.read_text(encoding="utf-8")
    other = "0" * 64
    changed = re.sub(
        r'running_manifest = "[0-9a-f]{64}"', f'running_manifest = "{other}"', source
    )
    with pytest.raises(AssertionError, match="Running manifest changed"):
        _verify_record(changed)


def test_pricing_inputs_match_the_boot_parser() -> None:
    """Require the complete tested card set and its compatibility boundary."""
    record = tomllib.loads(RECORD.read_text(encoding="utf-8"))
    build = record["build"]
    assert build["pricing"] == "config/pricing-snapshots", "Wrong image inputs"
    assert build["pricing_schemas"] == {
        "anthropic-2026-05.yaml": 1,
        "openai-2026-05.yaml": 1,
        "openai-2026-08.yaml": 1,
    }, "Missing or incompatible pricing card"
    assert any(
        "pricing_snapshot_id" in note and "reject" in note
        for note in record["differences"]
    ), "Legacy boot failure is undocumented"
