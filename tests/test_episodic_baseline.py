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
    assert run["order"] == [
        "preflight",
        "build",
        "create",
        "identify",
        "save",
        "load",
        "namespace",
        "bootstrap",
        "database",
        "migrate",
        "deploy",
        "write",
        "health",
        "create_profile",
        "list",
        "repeat",
        "persist",
        "verify",
        "delete",
        "absence",
    ], "Unsafe replay order"
    for step in run["order"]:
        assert run[step].strip(), f"Missing instructions for {step}"
    build = record["build"]
    assert build["config"] == build["archive_config"] == build["loaded_config"], (
        "Image changed"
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
