"""Verify inert declarations and exact host review."""

import dataclasses as dc
import typing as typ
from pathlib import Path
from unittest import mock

import hypothesis
import pytest
from hypothesis import strategies as st
from pytest_bdd import given, scenario, then, when

from khufu.application.checks import HostApproval, PlannedChecks, plan_checks
from khufu.schemas.contract import ContractError, decode
from khufu.schemas.envelope import Exit, Failure, encode

if typ.TYPE_CHECKING:
    import collections.abc as cabc

    import syrupy

from khufu.domain.contract import Contract

REV = "a" * 40
REPORT = "/checks/declarations/deterministic-report/"
IMAGE_FIELD = REPORT + "image"
PREFIX = "/checks/declarations/alembic-upgrade/"
FIXTURES = Path(__file__).parent / "fixtures/contracts"
EP = (FIXTURES / "episodic.toml").read_bytes()
GH = (FIXTURES / "ghillie.toml").read_bytes()


def test_missing_declaration() -> None:
    """An ID alone must never authorize work."""
    with pytest.raises(ContractError) as error:
        decode(GH.split(b"[checks.declarations")[0])
    assert error.value.failure.field == "/checks/functional/0", "Wrong reference"


@scenario("features/checks.feature", "A host migration requires exact review")
def test_trust() -> None:
    """Reach a refusal through the planning service."""


@given("a consumer with a host migration", target_fixture="consumer")
def _consumer() -> Contract:
    """Read the actual fixture.

    Returns
    -------
    Contract
        The consumer witness.
    """
    model = decode(EP)
    assert isinstance(model, Contract), "Missing contract"
    return model


@when("the plan omits host approval", target_fixture="refusal")
def _refuse(consumer: Contract) -> PlannedChecks | Failure:
    """Exercise omission.

    Returns
    -------
    PlannedChecks | Failure
        The consumer witness.
    """
    return plan_checks(consumer, REV)


@then("planning refuses before running any command")
def _assert_refused(refusal: PlannedChecks | Failure) -> None:
    """Observe the specific policy error."""
    assert isinstance(refusal, Failure), "Implicit permission"
    assert refusal.exit == Exit.POLICY_REFUSAL, "Wrong classification"
    assert refusal.code == "HOST_TRUST_REQUIRED", "Wrong reason"


def test_diagnostic(snapshot: syrupy.SnapshotAssertion) -> None:
    """Preserve the refusal pointer."""
    refusal = plan_checks(decode(EP), REV)
    assert isinstance(refusal, Failure), "Implicit approval"
    assert refusal.field == PREFIX + "entrypoint", "Wrong trust field"
    location = refusal.field.split("/")[1:]
    assert (refusal.code, location) == snapshot, "Unexpected diagnostic"


@pytest.fixture(autouse=True)
def _no_command() -> cabc.Iterator[None]:
    """Catch attempts to run a consumer process during planning."""
    with mock.patch(
        "subprocess.Popen", side_effect=AssertionError("unexpected command")
    ) as command:
        yield
        command.assert_not_called()


def test_exact_review() -> None:
    """Only the exact reviewed request may pass."""
    model = decode(EP)
    host, job = model.checks.ordered
    assert job.dependencies == (host.identifier,), "Dependency order lost"
    approval = HostApproval(model.application, REV, host)
    expected = PlannedChecks("episodic", REV, (host, job), (approval,))
    assert plan_checks(model, REV, (approval,)) == expected, "Approval not consumed"
    for stale in (
        dc.replace(approval, application="other"),
        dc.replace(approval, revision="b" * 40),
        *(
            dc.replace(approval, declaration=changed)
            for changed in (
                dc.replace(host, identifier="other"),
                dc.replace(host, entrypoint="other"),
                dc.replace(host, required=False),
            )
        ),
    ):
        result = plan_checks(model, REV, (stale,))
        assert isinstance(result, Failure), "Stale permission"
        assert result.exit == Exit.POLICY_REFUSAL, "Incorrect exit"


def test_report() -> None:
    """Keep the report operation and Secret reference inert."""
    model = decode(GH)
    result = plan_checks(model, REV)
    assert isinstance(result, PlannedChecks), "Missing plan"
    assert not result.approvals, "Unexpected host trust"
    (report,) = result.ordered
    assert report.identifier == "deterministic-report", "Wrong operation"
    assert report.secret_refs == ("GHILLIE_DATABASE_URL",), "Lost binding"
    assert isinstance(plan_checks(model, "main"), Failure), "Floating revision"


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
    expected = "/checks/declarations" + (f"/{extra}" if size <= 128 else "")
    assert failure.field == expected, "Wrong declaration"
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
