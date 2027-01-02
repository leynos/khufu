"""Guard against lost Episodic evidence and unsafe replay order.

The test-only verifier reads tests/fixtures/baseline/episodic/preview.toml.
It checks pricing records, command order, pinned images, writes, persistence
and teardown including node absence. The live preview is a separate manual run.
"""

import re
import tomllib
import typing as typ
from pathlib import Path

import pytest
import tomli_w
from hypothesis import assume, given, settings
from hypothesis import strategies as st

RECORD = Path(__file__).parent / "fixtures" / "baseline" / "episodic" / "preview.toml"


# Require complete commands or complete evidence-bearing lines. In particular
# a commented command, an echo or a missing write must not count as an action.
INSTRUCTIONS = {
    "preflight": "podman info; kind version; kubectl version --client; helm version",
    "build": 'podman build --tag "$image" .',
    "pull": 'podman pull "$node" || exit 1',
    "verify_node": (
        'expected="docker.io/kindest/node@${node##*@}"\n'
        'podman image inspect "$node" --format '
        "'{{range .RepoDigests}}{{println .}}{{end}}' "
        '| grep -Fx -- "$expected" || exit 1'
    ),
    "create": (
        'kind create cluster --name "$cluster" --config - --wait 180s '
        '--image "$node" --kubeconfig "$KUBECONFIG"'
    ),
    "identify": (
        "Require mode 0600 and kind-$cluster context. Record podman inspect "
        '"$cluster-control-plane" ID and published port.\n'
        "Match API endpoint and CA to the container and kubectl get ns kube-system "
        "-o jsonpath='{.metadata.uid}'\n"
        "to the node administrator view. Repeat before mutations. Stop on mismatch."
    ),
    "save": 'podman save --output "$run/image.tar" "$image"',
    "load": 'kind load image-archive "$run/image.tar" --name "$cluster"',
    "namespace": (
        "kubectl create namespace episodic --dry-run=client "
        "-o yaml | kubectl apply -f -"
    ),
    "bootstrap": (
        "Pipe scripts.local_k8s.manifests.secret_manifest(config) to kubectl "
        "apply -f - without logging input."
    ),
    "database": (
        "Pipe local_postgres_manifest(config) to kubectl apply -f - in the same scope."
    ),
    "migrate": (
        "Run .venv/bin/alembic upgrade head twice. Confirm one alembic_version "
        "row at deployment.head and"
    ),
    "deploy": (
        'helm --kube-context "kind-$cluster" upgrade --install episodic '
        "charts/episodic --namespace episodic " + chr(92) + "\n"
        "  --values charts/episodic/values.local.yaml --wait --timeout 5m "
        '--set-string "image.tag=$tag"'
    ),
    "write": (
        'kubectl -n episodic exec "$pod" -- python -c '
        """'import tempfile; f=tempfile.TemporaryFile(dir="/tmp"); """
        """f.write(b"x"); f.close()'"""
    ),
    "health": (
        "kubectl -n episodic port-forward --address 127.0.0.1 svc/episodic :80\n"
        "GET /health/live and /health/ready on the allocated loopback port. "
        "Disable proxies and redirects."
    ),
    "create_profile": (
        "Follow tests/steps/source_intake_api_helpers.py with a fresh slug "
        "and idempotency key.\n"
        "Use the episodic-local api-bearer-token in memory. "
        "POST /v1/series-profiles and retain the returned ID."
    ),
    "list": "GET /v1/series-profiles and require the created ID among items.",
    "repeat": (
        "Reopen the verified PostgreSQL forward and run uv run --locked alembic "
        "upgrade head with child-only settings."
    ),
    "persist": (
        "Repeat the authenticated GET and require the same ID. Stop owned forwards."
    ),
    "verify": (
        "Recheck the original node, endpoint, CA, cluster UID and database "
        "identities before deletion."
    ),
    "delete": 'kind delete cluster --name "$cluster"',
    "absence": (
        'Check kind get clusters and podman container exists "$container" '
        "before removing private files."
    ),
}


def verify_preview(path: Path) -> None:
    """Check a record without executing commands, e.g. verify_preview(RECORD).

    Parameters
    ----------
    path : Path
        TOML file containing the observed preview and teardown.
    """
    with path.open("rb") as stream:
        _verify_record(tomllib.load(stream))


def _verify_instructions(run: dict[str, typ.Any]) -> None:
    """Keep instructions in execution order and reject unsafe shell guards."""
    line_steps = {"preflight", "create", "load", "bootstrap", "database", "migrate"}
    assert run["order"] == list(INSTRUCTIONS), "Unsafe replay order"
    for step, marker in INSTRUCTIONS.items():
        recipe = run[step].strip()
        if step in line_steps or step == "deploy":
            assert "|| true" not in recipe, f"Masked failure for {step}"
        lines = [recipe]
        if step in line_steps:
            lines = [line.strip() for line in recipe.splitlines()]
        assert marker in lines, f"Wrong instructions for {step}"


def _verify_pricing(record: dict[str, typ.Any]) -> None:
    """Preserve the card inventory and compatibility findings of the pinned run."""
    cards = record["build"].get("pricing_schemas")
    names = {"anthropic-2026-05.yaml", "openai-2026-05.yaml", "openai-2026-08.yaml"}
    assert isinstance(cards, dict), "Pricing inventory"
    assert cards.keys() == names, "Pricing inventory"
    assert all(type(v) is int and v == 1 for v in cards.values()), "Pricing schema"
    notes = record.get("differences", [])
    assert isinstance(notes, list), "Pricing compatibility"
    assert {
        "All three pricing cards now use schema_version 1 and service_kind llm.",
        (
            "The boot parser rejects the legacy cards beginning with "
            "pricing_snapshot_id. Copy the tested cards with the image."
        ),
    }.issubset(notes), "Pricing compatibility"


def _verify_record(record: dict[str, typ.Any]) -> None:
    """Check that the parsed witness supports the recorded outcome."""
    _verify_instructions(record["run"])
    _verify_pricing(record)
    build = record["build"]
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
        build["archive_config"],
        build["loaded_config"],
        build["loaded_manifest"],
        build["running_manifest"],
        record["cluster"]["container"],
        deployment["values"],
        deployment["postgres_manifest"],
        deployment["migration_sha256"],
        record["cluster"]["node"].partition("@sha256:")[2],
    ):
        assert re.fullmatch(r"[0-9a-f]{64}", digest), "Missing digest"
    assert build["config"] == build["archive_config"] == build["loaded_config"], (
        "Image changed"
    )
    assert build["loaded_manifest"] == build["running_manifest"], (
        "Running manifest changed"
    )
    operation = record["operation"]
    assert operation["write_succeeded"] is True, "Temporary write failed"
    assert operation["live_status"] == operation["ready_status"] == 200, "Health failed"
    assert operation["create_status"] == 201, "Creation failed"
    assert operation["list_status"] == operation["repeat_list_status"] == 200, (
        "Listing failed"
    )
    assert operation["created_id_listed"] is True, "Missing created profile"
    assert operation["same_id_after_upgrade"] is True, "Lost profile"
    teardown = record["teardown"]
    assert type(teardown["delete_exit"]) is int, "Invalid deletion status"
    assert type(teardown["container_exists_exit"]) is int, "Invalid absence status"
    assert teardown["delete_exit"] == 0, "Deletion failed"
    assert teardown["container_exists_exit"] == 1, "Unexpected node status"
    assert teardown["cluster_absent"] is True, "Cluster still present"


def _reject_field(directory: Path, field: str, changed: object, reason: str) -> None:
    """Mutate one qualified field and check the public verifier's diagnostic."""
    record = tomllib.loads(RECORD.read_text(encoding="utf-8"))
    section, key = field.split(".")
    record[section][key] = changed
    with pytest.raises(AssertionError, match=reason):
        verify_preview(_candidate(directory, record))


def test_preview_record_contract(tmp_path: Path) -> None:
    """Check the saved witness and a file with create_status changed to 500."""
    verify_preview(RECORD)
    _reject_field(tmp_path, "operation.create_status", 500, "Creation failed")


@pytest.mark.parametrize(
    ("before", "after", "reason"),
    [
        ('"migrate", "deploy"', '"deploy", "migrate"', "Unsafe replay order"),
        ("podman pull", "echo", "Wrong instructions for pull"),
        ("grep -Fx", "echo", "Wrong instructions for verify_node"),
        ("--timeout 5m", "--timeout 5m || true", "Masked failure for deploy"),
        ('"verify_node", "create"', '"create", "verify_node"', "Unsafe replay order"),
        ("anthropic-2026-05.yaml", "unknown.yaml", "Pricing inventory"),
        ('"openai-2026-05.yaml" = 1', "", "Pricing inventory"),
        ('"openai-2026-08.yaml" = 1', '"openai-2026-08.yaml" = 2', "Pricing schema"),
        ('"openai-2026-05.yaml" = 1', '"openai-2026-05.yaml" = true', "Pricing schema"),
        ("rejects the legacy", "accepts the legacy", "Pricing compatibility"),
        ("pricing_snapshot_id", "", "Pricing compatibility"),
        ("service_kind llm", "service_kind other", "Pricing compatibility"),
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
def test_incomplete_witness_is_rejected(
    tmp_path: Path, before: str, after: str, reason: str
) -> None:
    """Prove that a healthy preview cannot mask missing evidence."""
    source = RECORD.read_text(encoding="utf-8")
    assert source.count(before) == 1, "Negative control not unique"
    with pytest.raises(AssertionError, match=reason):
        verify_preview(_candidate(tmp_path, source.replace(before, after)))


def test_record_rejects_different_manifest_fields(tmp_path: Path) -> None:
    """Check recorded identifiers only, without contacting the running pod."""
    source = RECORD.read_text(encoding="utf-8")
    other = "0" * 64
    changed = re.sub(
        r'running_manifest = "[0-9a-f]{64}"', f'running_manifest = "{other}"', source
    )
    with pytest.raises(AssertionError, match="Running manifest changed"):
        verify_preview(_candidate(tmp_path, changed))


def _candidate(directory: Path, source: str | dict[str, typ.Any]) -> Path:
    """Save a mutated record for validation through the public file API.

    Returns
    -------
    Path
        Candidate TOML file.
    """
    path = directory / "preview.toml"
    content = source if isinstance(source, str) else tomli_w.dumps(source)
    path.write_text(content, encoding="utf-8")
    return path


@pytest.fixture(scope="module")
def property_dir(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Reuse a worker-private file overwritten for each Hypothesis example.

    Returns
    -------
    Path
        Private directory for generated witnesses.
    """
    return tmp_path_factory.mktemp("preview")


@pytest.mark.parametrize(
    ("field", "changed", "reason"),
    [
        ("operation.live_status", 500, "Health failed"),
        ("operation.ready_status", 503, "Health failed"),
        ("operation.create_status", 500, "Creation failed"),
        ("operation.list_status", 500, "Listing failed"),
        ("operation.repeat_list_status", 500, "Listing failed"),
        ("teardown.delete_exit", False, "Invalid deletion status"),
        ("teardown.container_exists_exit", True, "Invalid absence status"),
        ("teardown.delete_exit", 1, "Deletion failed"),
        ("teardown.container_exists_exit", 0, "Unexpected node status"),
        ("build.config", "0" * 64, "Image changed"),
        ("build.archive_config", "0" * 64, "Image changed"),
        ("build.loaded_config", "0" * 64, "Image changed"),
        ("build.loaded_manifest", "0" * 64, "Running manifest changed"),
    ],
)
def test_inconsistent_result(
    tmp_path: Path, field: str, changed: object, reason: str
) -> None:
    """Each individual observation must support the claimed result."""
    _reject_field(tmp_path, field, changed, reason)


@pytest.mark.parametrize(
    "key", ["application", "comparison", "khufu", "migration_revision"]
)
def test_missing_revision(tmp_path: Path, key: str) -> None:
    """A short revision cannot uniquely establish the input."""
    record = tomllib.loads(RECORD.read_text(encoding="utf-8"))
    target = record["deployment"] if key == "migration_revision" else record
    target[key] = target[key][:7]
    with pytest.raises(AssertionError, match="Missing revision"):
        verify_preview(_candidate(tmp_path, record))


@pytest.mark.parametrize(
    ("section", "key"),
    [
        ("build", "runtime_base_digest"),
        ("build", "dockerfile"),
        ("build", "lock"),
        ("build", "project"),
        ("build", "config"),
        ("build", "archive_config"),
        ("build", "loaded_config"),
        ("build", "loaded_manifest"),
        ("build", "running_manifest"),
        ("cluster", "container"),
        ("cluster", "node"),
        ("deployment", "values"),
        ("deployment", "postgres_manifest"),
        ("deployment", "migration_sha256"),
    ],
)
def test_missing_digest(tmp_path: Path, section: str, key: str) -> None:
    """Require the digest for each independent artefact, including aliases."""
    record = tomllib.loads(RECORD.read_text(encoding="utf-8"))
    record[section][key] = record[section][key][:-1]
    with pytest.raises(AssertionError, match="Missing digest"):
        verify_preview(_candidate(tmp_path, record))


_HEX = "0123456789abcdef"


@given(st.text(alphabet=_HEX, min_size=64, max_size=64))
@settings(deadline=None)
def test_complete_digest(property_dir: Path, digest: str) -> None:
    """The node reference must include the digest algorithm."""
    record = tomllib.loads(RECORD.read_text(encoding="utf-8"))
    node = record["cluster"]["node"].split("@")[0]
    record["cluster"]["node"] = f"{node}@sha256:{digest}"
    verify_preview(_candidate(property_dir, record))
    record["cluster"]["node"] = f"{node}@{digest}"
    with pytest.raises(AssertionError, match="Missing digest"):
        verify_preview(_candidate(property_dir, record))


@given(
    st.one_of(
        st.text(max_size=100),
        st.text(alphabet=_HEX + "ABCDEF", min_size=64, max_size=64),
    )
)
@settings(deadline=None)
def test_malformed_digest(property_dir: Path, digest: str) -> None:
    """Reject wrong lengths, uppercase hex and non-hex characters."""
    assume(len(digest) != 64 or not set(digest) <= set(_HEX))
    _reject_field(property_dir, "deployment.migration_sha256", digest, "Missing digest")


def test_failed_temporary_write(tmp_path: Path) -> None:
    """Profile persistence cannot compensate for a failed temporary write."""
    _reject_field(
        tmp_path,
        "operation.write_succeeded",
        changed=False,
        reason="Temporary write failed",
    )


@given(st.permutations(list(INSTRUCTIONS)))
@settings(deadline=None)
def test_reordered_plan(property_dir: Path, order: list[str]) -> None:
    """Every non-identity permutation invalidates the run."""
    assume(order != list(INSTRUCTIONS))
    _reject_field(property_dir, "run.order", order, "Unsafe replay order")
