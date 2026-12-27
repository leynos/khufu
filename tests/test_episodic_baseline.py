"""Guard against lost Episodic evidence and unsafe replay order.

The test-only verifier reads tests/fixtures/baseline/episodic/preview.toml.
It checks command order and instructions, pinned images, writes, persistence
and teardown including node absence. The live preview is a separate manual run.
"""

import re
import tomllib
import typing as typ
from pathlib import Path

import pytest
from hypothesis import assume, given
from hypothesis import strategies as st

RECORD = Path(__file__).parent / "fixtures" / "baseline" / "episodic" / "preview.toml"


def verify_preview(path: Path) -> None:
    """Check one saved record, for example verify_preview(RECORD).

    This file boundary never executes the recorded commands.
    """
    _verify_record(_read(path))


def _verify_instructions(run: dict[str, typ.Any]) -> None:
    """Keep instructions in execution order and reject unsafe shell guards."""
    instructions = {
        "preflight": "podman info",
        "build": 'podman build --tag "$image" .',
        "pull": 'podman pull "$node" || exit 1',
        "verify_node": (
            'expected="docker.io/kindest/node@${node##*@}"\n'
            'podman image inspect "$node" --format '
            "'{{range .RepoDigests}}{{println .}}{{end}}' "
            '| grep -Fx -- "$expected" || exit 1'
        ),
        "create": "kind create cluster",
        "identify": "kubectl get ns kube-system",
        "save": 'podman save --output "$run/image.tar" "$image"',
        "load": "kind load image-archive",
        "namespace": (
            "kubectl create namespace episodic --dry-run=client -o yaml "
            "| kubectl apply -f -"
        ),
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
        "delete": 'kind delete cluster --name "$cluster"',
        "absence": "podman container exists",
    }
    assert run["order"] == list(instructions), "Unsafe replay order"
    for step, marker in instructions.items():
        recipe = run[step].strip()
        if step in {"build", "save", "namespace", "pull", "verify_node", "delete"}:
            assert recipe == marker, f"Wrong instructions for {step}"
        else:
            assert marker in recipe, f"Wrong instructions for {step}"
        assert "|| true" not in recipe, f"Masked failure for {step}"


def _verify_record(record: dict[str, typ.Any]) -> None:
    """Check that the parsed witness supports the recorded outcome."""
    _verify_instructions(record["run"])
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


def test_preview_record_contract(tmp_path: Path) -> None:
    """Check both the saved witness and a file missing its write evidence."""
    verify_preview(RECORD)
    candidate = tmp_path / "preview.toml"
    source = RECORD.read_text(encoding="utf-8")
    candidate.write_text(
        source.replace("create_status = 201", "create_status = 500"), encoding="utf-8"
    )
    with pytest.raises(AssertionError, match="Creation failed"):
        verify_preview(candidate)


@pytest.mark.parametrize(
    ("before", "after", "reason"),
    [
        ('"migrate", "deploy"', '"deploy", "migrate"', "Unsafe replay order"),
        ("podman pull", "echo", "Wrong instructions for pull"),
        ("grep -Fx", "echo", "Wrong instructions for verify_node"),
        ("--timeout 5m", "--timeout 5m || true", "Masked failure for deploy"),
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
        _verify_record(tomllib.loads(source.replace(before, after)))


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
        _verify_record(tomllib.loads(swapped))


def test_record_rejects_different_manifest_fields() -> None:
    """Check recorded identifiers only, without contacting the running pod."""
    source = RECORD.read_text(encoding="utf-8")
    other = "0" * 64
    changed = re.sub(
        r'running_manifest = "[0-9a-f]{64}"', f'running_manifest = "{other}"', source
    )
    with pytest.raises(AssertionError, match="Running manifest changed"):
        _verify_record(tomllib.loads(changed))


def test_pricing_record_lists_cards_and_compatibility() -> None:
    """Require the complete tested card set and its compatibility boundary."""
    record = _read()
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


@pytest.mark.parametrize("step", ["pull", "verify_node"])
@pytest.mark.parametrize("replacement", ["", " || true", " || exit 1 || true"])
def test_failed_node_command_must_stop(step: str, replacement: str) -> None:
    """A missing or masked failure guard must prevent replay."""
    source = RECORD.read_text(encoding="utf-8")
    recipe = tomllib.loads(source)["run"][step]
    broken = recipe.replace(" || exit 1", replacement)
    with pytest.raises(AssertionError, match=f"Wrong instructions for {step}"):
        _verify_record(tomllib.loads(source.replace(recipe, broken)))


def _read(path: Path = RECORD) -> dict[str, typ.Any]:
    """Load an independent witness for each mutation.

    Returns
    -------
    dict[str, Any]
        A fresh record, including its mutable step order.
    """
    with path.open("rb") as stream:
        return tomllib.load(stream)


@pytest.mark.parametrize(
    ("section", "key", "changed", "reason"),
    [
        ("operation", "live_status", 500, "Health failed"),
        ("operation", "ready_status", 503, "Health failed"),
        ("operation", "create_status", 500, "Creation failed"),
        ("operation", "list_status", 500, "Listing failed"),
        ("operation", "repeat_list_status", 500, "Listing failed"),
        ("teardown", "delete_exit", False, "Invalid deletion status"),
        ("teardown", "container_exists_exit", True, "Invalid absence status"),
        ("teardown", "delete_exit", 1, "Deletion failed"),
        ("teardown", "container_exists_exit", 0, "Unexpected node status"),
        ("build", "config", "0" * 64, "Image changed"),
        ("build", "archive_config", "0" * 64, "Image changed"),
        ("build", "loaded_config", "0" * 64, "Image changed"),
        ("build", "loaded_manifest", "0" * 64, "Running manifest changed"),
    ],
)
def test_inconsistent_result(
    section: str, key: str, changed: object, reason: str
) -> None:
    """Each individual observation must support the claimed result."""
    record = _read()
    record[section][key] = changed
    with pytest.raises(AssertionError, match=reason):
        _verify_record(record)


@pytest.mark.parametrize(
    "key", ["application", "comparison", "khufu", "migration_revision"]
)
def test_missing_revision(key: str) -> None:
    """A short revision cannot uniquely establish the input."""
    record = _read()
    target = record["deployment"] if key == "migration_revision" else record
    target[key] = target[key][:7]
    with pytest.raises(AssertionError, match="Missing revision"):
        _verify_record(record)


@pytest.mark.parametrize(
    ("section", "key"),
    [
        *[
            ("build", name)
            for name in (
                "runtime_base_digest",
                "dockerfile",
                "lock",
                "project",
                "config",
                "archive_config",
                "loaded_config",
                "loaded_manifest",
                "running_manifest",
            )
        ],
        ("cluster", "container"),
        ("cluster", "node"),
        ("deployment", "values"),
        ("deployment", "postgres_manifest"),
        ("deployment", "migration_sha256"),
    ],
)
def test_missing_digest(section: str, key: str) -> None:
    """Require the digest for each independent artefact, including aliases."""
    record = _read()
    record[section][key] = record[section][key][:-1]
    with pytest.raises(AssertionError, match="Missing digest"):
        _verify_record(record)


_STEPS = _read()["run"]["order"]
_HEX = "0123456789abcdef"


@pytest.mark.parametrize("step", _STEPS)
def test_missing_instruction(step: str) -> None:
    """Ordered labels without the corresponding instructions are insufficient."""
    record = _read()
    record["run"][step] = ""
    with pytest.raises(AssertionError, match=f"Wrong instructions for {step}"):
        _verify_record(record)


@given(st.permutations(_STEPS))
def test_reordered_plan(order: list[str]) -> None:
    """Every non-identity permutation invalidates the run."""
    assume(order != _STEPS)
    record = _read()
    record["run"]["order"] = order
    with pytest.raises(AssertionError, match="Unsafe replay order"):
        _verify_record(record)


@given(st.text(alphabet=_HEX, min_size=64, max_size=64))
def test_complete_digest(digest: str) -> None:
    """The node reference must include the digest algorithm."""
    record = _read()
    node = record["cluster"]["node"].split("@")[0]
    record["cluster"]["node"] = f"{node}@sha256:{digest}"
    _verify_record(record)
    record["cluster"]["node"] = f"{node}@{digest}"
    with pytest.raises(AssertionError, match="Missing digest"):
        _verify_record(record)


@given(
    st.one_of(
        st.text(max_size=100),
        st.text(alphabet=_HEX + "ABCDEF", min_size=64, max_size=64),
    )
)
def test_malformed_digest(digest: str) -> None:
    """Reject wrong lengths, uppercase hex and non-hex characters."""
    assume(len(digest) != 64 or not set(digest) <= set(_HEX))
    record = _read()
    record["deployment"]["migration_sha256"] = digest
    with pytest.raises(AssertionError, match="Missing digest"):
        _verify_record(record)


def _check_creation(script: str) -> None:
    """Compare the ExecPlan commands with the validated replay instructions."""
    record = _read()
    _verify_record(record)
    run = record["run"]
    prefix = [
        f"node={record['cluster']['node']}",
        run["pull"],
        *run["verify_node"].splitlines(),
    ]
    lines = script.splitlines()
    assert lines[: len(prefix)] == prefix, "Unsafe creation preconditions"
    creation = run["create"].removeprefix("Pipe cluster.config to ")
    assert lines[len(prefix) :] == creation.splitlines(), "Wrong creation command"


def _creation_block() -> str:
    """Read the actual node creation example.

    Returns
    -------
    str
        The shell block used for manual cluster creation.
    """
    plan = Path(__file__).resolve().parents[1] / "docs/execplans/roadmap-1.2.1.md"
    return plan.read_text(encoding="utf-8").split("```bash\n", 1)[1].split("```", 1)[0]


def test_documented_creation_order() -> None:
    """Keep both failure guards ahead of cluster creation in the published recipe."""
    _check_creation(_creation_block())


@pytest.mark.parametrize("index", [1, 3])
@pytest.mark.parametrize("move", [False, True])
def test_broken_creation_block(index: int, *, move: bool) -> None:
    """Dropping or delaying pull or verification must invalidate the example."""
    lines = _creation_block().splitlines()
    command = lines.pop(index)
    if move:
        lines.append(command)
    with pytest.raises(AssertionError, match="Unsafe creation preconditions"):
        _check_creation("\n".join(lines))
