"""Verify closed check declarations, limits, and pinned image inputs."""

import dataclasses as dc
from pathlib import Path

import hypothesis
import pytest
from hypothesis import strategies as st

from khufu.application.checks import HostApproval, plan_checks
from khufu.cli.checks import failure
from khufu.domain.checks import CheckRefusal
from khufu.schemas.contract import ContractError, decode
from khufu.schemas.envelope import encode

FIXTURES = Path(__file__).parent / "fixtures/contracts"
EP = (FIXTURES / "episodic.toml").read_bytes()
GH = (FIXTURES / "ghillie.toml").read_bytes()
REPORT = "/checks/declarations/deterministic-report/"
IMAGE_FIELD = REPORT + "image"
PREFIX = "/checks/declarations/alembic-upgrade/"


@pytest.mark.parametrize(
    ("old", "new", "field"),
    [
        (
            b"dependencies = []",
            b'dependencies = ["series-profile-create-read"]',
            "dependencies/0",
        ),
        (b"dependencies = []", b'dependencies = ["unknown"]', "dependencies/0"),
        (b"dependencies = []", b'dependencies = ["a","a"]', "dependencies/1"),
        (b"180", b"inf", "deadline_seconds"),
        (b"180", b"true", "deadline_seconds"),
        (b"true", b"1", "required"),
        (b'"host"', b'"shell"', "executor"),
        (b'"exit-v1"', b'"python"', "result_schema"),
        (b'entrypoint = "alembic-upgrade"', b'entrypoint = "run; me"', "entrypoint"),
        (b'category = "migrations"', b'category = "functional"', "category"),
    ],
)
def test_bad_declaration(old: bytes, new: bytes, field: str) -> None:
    """Trace malformed fields and invalid dependency edges."""
    with pytest.raises(ContractError) as error:
        decode(EP.replace(old, new, 1))
    expected = (
        "/checks/declarations/series-profile-create-read/"
        if b"series-profile" in new
        else PREFIX
    )
    assert error.value.failure.field == expected + field, "Incorrect field"


@hypothesis.given(
    st.sampled_from([
        "category",
        "dependencies",
        "deadline_seconds",
        "executor",
        "required",
        "entrypoint",
        "result_schema",
        "artefacts",
    ])
)
def test_required(key: str) -> None:
    """Each declaration field must be provided explicitly."""
    line = next(
        line for line in EP.splitlines() if line.startswith(key.encode() + b" =")
    )
    with pytest.raises(ContractError) as error:
        decode(EP.replace(line, b"", 1))
    assert error.value.failure.field == PREFIX + key, "Missing field defaulted"


@pytest.mark.parametrize(
    "key",
    ["create_cluster", "delete_namespace", "provision", "trust", "shell", "image"],
)
def test_closed(key: str) -> None:
    """No lifecycle or self-approval data may enter a host request."""
    with pytest.raises(ContractError) as error:
        decode(
            EP.replace(
                b"deadline_seconds", f'{key} = "canary"\ndeadline_seconds'.encode(), 1
            )
        )
    assert error.value.failure.field == PREFIX.rstrip("/"), "Unexpected capability"
    assert "canary" not in repr(error.value.failure), "Rejected value leaked"


@pytest.mark.parametrize(
    "repository", ["repo/image", "registry.example:5000/my__app/test--job:v1"]
)
def test_pinned_job(repository: str) -> None:
    """Allow an immutable test image and reject floating tags."""
    image = repository + "@sha256:" + "a" * 64
    model = decode(GH + f'image = "{image}"'.encode())
    assert model.checks.ordered[0].image == image, "Image not retained"
    with pytest.raises(ContractError) as error:
        decode(GH + b'image = "repo/image:latest"')
    assert error.value.failure.field == IMAGE_FIELD, "Missing pin"


@hypothesis.given(deadline=st.integers(max_value=0), reverse=st.booleans())
def test_dependency_order(*, deadline: int, reverse: bool) -> None:
    """Table order is inert, and non-positive deadlines are refused."""
    root, host, job = EP.split(b"[checks.declarations.")
    parts = (job, host) if reverse else (host, job)
    raw = root + b"".join(b"[checks.declarations." + part for part in parts)
    assert decode(raw) == decode(EP), "Input order affected checks"
    with pytest.raises(ContractError) as error:
        decode(raw.replace(b"180", str(deadline).encode()))
    assert error.value.failure.field == PREFIX + "deadline_seconds", "Invalid deadline"


@hypothesis.given(name=st.from_regex(r"[a-z][a-z0-9_-]{0,40}", fullmatch=True))
def test_duplicate_reference(name: str) -> None:
    """A category cannot reference a check twice."""
    raw = GH.replace(b"deterministic-report", name.encode())
    raw = raw.replace(b"functional = [", f'functional = ["{name}", '.encode())
    with pytest.raises(ContractError) as error:
        decode(raw)
    assert error.value.failure.field == "/checks/functional/1", "Lost duplicate"


@hypothesis.given(
    component=st.sampled_from(["", ".", "..", "-job", "job_", "a..b", "a___b", "a:b"]),
    length=st.integers(min_value=1, max_value=30),
)
@hypothesis.example(component="", length=1)
@hypothesis.example(component="/", length=5)
def test_invalid_repository(component: str, length: int) -> None:
    """A digest cannot make an invalid repository component safe to execute."""
    image = f"repo/{component}/{'a' * length}@sha256:" + "a" * 64
    with pytest.raises(ContractError) as error:
        decode(GH + f'image = "{image}"'.encode())
    assert error.value.failure.field == IMAGE_FIELD, "Wrong field"


@hypothesis.settings(max_examples=15, deadline=None)
@hypothesis.given(
    count=st.integers(min_value=1, max_value=128),
    size=st.integers(min_value=1, max_value=300),
)
@hypothesis.example(count=1, size=32)
@hypothesis.example(count=128, size=128)
@hypothesis.example(count=1, size=129)
def test_unreferenced_diagnostic(count: int, size: int) -> None:
    """Neither user-supplied alternatives nor huge keys can inflate an error."""
    root, declaration = GH.split(b"[checks.declarations.")
    names = [f"probe{i:0123}" for i in range(count)]
    ids = ", ".join(f'"{name}"' for name in names)
    raw = root.replace(b'"deterministic-report"', ids.encode()) + b"".join(
        b"[checks.declarations."
        + declaration.replace(b"deterministic-report", name.encode())
        for name in names
    )
    extra = "z" * size
    with pytest.raises(ContractError) as error:
        decode(raw + f"[checks.declarations.{extra}]".encode())
    failure = error.value.failure
    assert failure.field == "/checks/declarations", "Wrong declaration"
    assert not failure.allowed, "Dynamic IDs exposed"
    wire = encode(failure, command="", request_id="") + "\n"
    assert len(wire.encode()) <= 512, "Unbounded diagnostic"


@hypothesis.given(
    unit=st.sampled_from(["a", "~/", "界", "🚀", '"', "\\"]),
    size=st.integers(min_value=1, max_value=1000),
    identifier_size=st.sampled_from([1, 128]),
)
@hypothesis.example(unit="a", size=1000, identifier_size=1)
@hypothesis.example(unit="a", size=176, identifier_size=1)
@hypothesis.example(unit="a", size=177, identifier_size=1)
@hypothesis.example(unit="~/", size=2, identifier_size=1)
@hypothesis.example(unit="🚀", size=30, identifier_size=128)
def test_unknown_check_field(unit: str, size: int, identifier_size: int) -> None:
    """Bound the envelope and never reflect rejected key text."""
    name = "a" * identifier_size
    key = unit * size
    raw = GH.replace(b"deterministic-report", name.encode())
    with pytest.raises(ContractError) as error:
        decode(raw + f"'{key}' = 'canary'".encode())
    failure = error.value.failure
    parent = f"/checks/declarations/{name}"
    assert failure.field == parent, "Reflected untrusted key"
    wire = encode(failure, command="", request_id="") + "\n"
    assert len(wire.encode()) <= 512, "Unbounded unknown field"
    assert "canary" not in wire, "Reflected rejected value"


@pytest.mark.parametrize("prefix", ["", "localhost:5000/", "registry.example:5000/"])
@pytest.mark.parametrize("suffix", ["", ":v1"])
@pytest.mark.parametrize("namespace", ["", "org/"])
def test_repository_limit(prefix: str, suffix: str, namespace: str) -> None:
    """Count the complete path without the registry, optional tag or digest."""
    digest = "@sha256:" + "a" * 64
    repo = namespace + "a" * (255 - len(namespace))
    image = f"{prefix}{repo}{suffix}{digest}"
    model = decode(GH + f'image = "{image}"'.encode())
    assert model.checks.ordered[0].image == image, "Valid 255-byte path refused"
    invalid = f"{prefix}{repo}a{suffix}{digest}"
    with pytest.raises(ContractError) as error:
        decode(GH + f'image = "{invalid}"'.encode())
    assert error.value.failure.field == IMAGE_FIELD, "Missing path limit"


def test_complete_image_limit() -> None:
    """Reach the maximum DNS, port, path, tag and digest together."""
    host = ".".join(["a" * 63] * 3 + ["b" * 61])
    suffix = "/" + "p" * 255 + ":" + "t" * 128 + "@sha256:" + "a" * 64
    image = host + ":65535" + suffix
    assert len(image.encode()) == 716, "Incomplete maximum"
    assert (
        decode(GH + f'image = "{image}"'.encode()).checks.ordered[0].image == image
    ), "Valid maximum rejected"


@pytest.mark.parametrize(
    "registry",
    [
        "a" * 10000 + ".test",
        "a" * 64 + ".test",
        ".".join(["a" * 63] * 3 + ["b" * 62]),
        "registry:65536",
        "registry:0",
        "registry:000001",
    ],
)
def test_bad_registry(registry: str) -> None:
    """Reject oversized names and invalid registry ports."""
    image = registry + "/job@sha256:" + "a" * 64
    with pytest.raises(ContractError) as error:
        decode(GH + f'image = "{image}"'.encode())
    assert error.value.failure.field == IMAGE_FIELD, "Wrong image field"


def test_artefact_limit() -> None:
    """Distinguish a full list from the first excess artefact."""
    names = [f"id{i}" for i in range(129)]
    data = GH.replace(b'["report"]', str(names[:-1]).encode())
    assert decode(data).checks.ordered[0].artefacts == tuple(names[:-1]), (
        "Full list rejected"
    )
    with pytest.raises(ContractError) as error:
        decode(GH.replace(b'["report"]', str(names).encode()))
    assert error.value.failure.field == REPORT + "artefacts", "Lost list"


@pytest.mark.parametrize(
    "key", ["functional", "fixtures", "migrations", "dependencies", "secret_refs"]
)
def test_collection_limit(key: str) -> None:
    """Report the oversized collection before attempting reference resolution."""
    prefix = "/checks/" if key in {"functional", "fixtures", "migrations"} else REPORT
    entries = str([f"id{i}" for i in range(129)])
    body = GH.decode()
    if key in {"fixtures", "migrations"}:
        body = body.replace("[checks]", f"[checks]\n{key} = []")
    original = next(line for line in body.splitlines() if line.startswith(key + " ="))
    with pytest.raises(ContractError) as error:
        decode(body.replace(original, f"{key} = {entries}").encode())
    assert error.value.failure.field == prefix + key, "Lost collection"


def test_secret_reference_limit() -> None:
    """Bound even resolved Secret references."""
    reference = b"S" * 128
    data = GH.replace(b"GHILLIE_DATABASE_URL", reference)
    assert decode(data).checks.ordered[0].secret_refs == (reference.decode(),), (
        "Lost name"
    )
    with pytest.raises(ContractError) as error:
        decode(data.replace(reference, reference + b"S"))
    assert error.value.failure.field == REPORT + "secret_refs/0", "Lost reference"


def test_reference_order_and_identity() -> None:
    """Direct construction preserves category priority and one-to-one binding."""
    checks = decode(EP).checks
    host, job = checks.ordered
    free = dc.replace(job, dependencies=())
    for invalid in (
        (host,),
        (host, job, job),
        (free, host),
        (host, dc.replace(job, category="fixtures")),
        (host, dc.replace(job, dependencies=("unknown",))),
    ):
        with pytest.raises(ValueError, match="Invalid application requirement"):
            dc.replace(checks, ordered=invalid)
    with pytest.raises(ValueError, match="Invalid application requirement"):
        dc.replace(checks, fixtures=(host.identifier,))
    assert dc.replace(checks, ordered=(host, free)).consistent(), "Valid order refused"


def test_job_secret_reference_must_be_declared() -> None:
    """Reject a job Secret name with no matching environment declaration."""
    declaration = b'secret_refs = ["GHILLIE_DATABASE_URL"]'
    undeclared = b'secret_refs = ["UNDECLARED_SECRET"]'
    with pytest.raises(ContractError) as error:
        decode(GH.replace(declaration, undeclared, 1))
    assert error.value.failure.field == (
        "/checks/declarations/deterministic-report/secret_refs/0"
    ), "Undeclared Secret reference accepted"


def test_incomplete_ingress_precedes_category_mismatch() -> None:
    """Chart validation must precede check declaration validation."""
    data = GH.replace(
        b"[chart.bindings]", b'[chart.bindings]\ningress_host = "ingress.host"'
    )
    with pytest.raises(ContractError) as error:
        decode(data.replace(b'category = "functional"', b'category = "fixtures"'))
    assert error.value.failure.field == "/chart/bindings/ingress_enabled", (
        "Lost ingress error"
    )


@pytest.mark.parametrize(
    ("target", "field", "value"),
    [
        ("application", "application", "Invalid"),
        ("variable", "name", "bad-name"),
        ("job", "identifier", "bad name"),
        ("job", "identifier", []),
        ("job", "deadline_seconds", 0),
        ("job", "deadline_seconds", 2**63),
        ("job", "deadline_seconds", True),
        ("job", "required", 1),
        ("job", "result_schema", "python"),
        ("job", "entrypoint", "script"),
        ("job", "executor", "shell"),
        ("job", "secret_refs", ("UNKNOWN",)),
        ("job", "secret_refs", ("GHILLIE_DATABASE_URL",) * 2),
        ("job", "secret_refs", ["GHILLIE_DATABASE_URL"]),
        ("job", "artefacts", ("a", "a")),
        ("job", "artefacts", ("bad name",)),
        ("host", "image", "registry.example/app@sha256:" + "a" * 64),
        ("host", "secret_refs", ("DATABASE_URL",)),
    ],
)
def test_direct_refusal(target: str, field: str, value: object) -> None:
    """Bypass construction on fresh values to isolate the planner's validation."""
    candidate = decode(EP if target == "host" else GH)
    declaration = candidate.checks.ordered[0]
    if target == "variable":
        # A dangling reference would mask a missing variable-name check.
        object.__setattr__(declaration, "secret_refs", ())
    subject = {"application": candidate, "variable": candidate.environment[0]}
    object.__setattr__(subject.get(target, declaration), field, value)
    revision = "a" * 40
    approvals = ()
    if target == "host":
        approvals = (HostApproval(candidate.application, revision, declaration),)
    result = plan_checks(candidate, revision, approvals)
    assert isinstance(result, CheckRefusal), "Invalid direct declaration accepted"
    assert failure(result).code == "INVALID_CHECKS", "Wrong validation refusal"
