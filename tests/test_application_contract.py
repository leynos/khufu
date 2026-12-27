"""Test the closed v1 schema against real consumer distinctions and injected drift."""

import dataclasses as dc
import secrets
import typing as typ
from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import strategies as st

from khufu.schemas.contract import ContractError, decode
from khufu.schemas.envelope import Exit

if typ.TYPE_CHECKING:
    import syrupy

FIXTURES = Path(__file__).parent / "fixtures/contracts"
EXAMPLE = (FIXTURES / "corbusier.toml").read_bytes()
FORBIDDEN = (
    "cluster_engine",
    "kind",
    "operator",
    "chart_version",
    "raw_manifest",
    "controller_image",
    "readiness_algorithm",
    "lifecycle_hook",
    "a~/b",
)


def test_design_example() -> None:
    """Preserve both service requirements and the matching environment codecs."""
    model = decode(EXAMPLE)
    assert model.application == "corbusier", "Incorrect app"
    assert model.postgres is not None, "Missing database"
    assert model.postgres.instances == 1, "Missing database"
    assert model.cache is not None, "Missing cache"
    assert model.cache.topology == "single-primary", "Missing cache"
    assert model.environment[1].codec == "redis-uri", "Wrong cache codec"
    assert not model.storage.writable_paths, "Invented writable path"


@given(
    st.sampled_from(FORBIDDEN),
    st.sampled_from((
        "",
        "chart",
        "chart.bindings",
        "services.postgres",
        "environment.DATABASE_URL",
    )),
)
def test_forbidden_fields(field: str, table: str) -> None:
    """A forbidden key must fail exactly where it entered the valid document."""
    text = EXAMPLE.decode()
    injection = f'"{field}" = true\n'
    marker = f"[{table}]\n"
    source = text.replace(marker, marker + injection) if table else injection + text
    with pytest.raises(ContractError) as caught:
        decode(source.encode())
    problem = caught.value.failure
    prefix = "/" + table.replace(".", "/") if table else ""
    pointer = prefix + "/" + field.replace("~", "~0").replace("/", "~1")
    assert problem.field == pointer, "Wrong JSON Pointer"
    assert problem.allowed, "No alternatives"
    assert field not in problem.allowed, "Forbidden option advertised"
    assert problem.exit == Exit.INVALID_INPUT, "Wrong error class"


@pytest.mark.parametrize(
    ("old", "new", "pointer"),
    [
        ("schema_version = 1", "schema_version = true", "/schema_version"),
        ("instances = 1", "instances = false", "/services/postgres/instances"),
        ("instances = 1", "instances = 0", "/services/postgres/instances"),
        ("redis-uri", "postgresql-uri", "/environment/VALKEY_URL/codec"),
        ("single-primary", "replicas", "/services/cache/topology"),
        ("image.repository", "image..repository", "/chart/bindings/image_repository"),
        ('context = "."', 'context = "../"', "/image/context"),
        ("Dockerfile", "/Dockerfile", "/image/dockerfile"),
        ("charts/corbusier/values.local.yaml", "../../escape", "/chart/values/0"),
    ],
)
def test_bad_leaf(old: str, new: str, pointer: str) -> None:
    """Require the original location even when validating an array element."""
    with pytest.raises(ContractError) as caught:
        decode(EXAMPLE.replace(old.encode(), new.encode()))
    assert caught.value.failure.field == pointer, "Incorrect field"


@pytest.mark.parametrize("data", [b"\xff", b"a=1\na=2", b"["])
def test_malformed(data: bytes) -> None:
    """A syntax failure is local to the document root."""
    with pytest.raises(ContractError) as caught:
        decode(data)
    assert caught.value.failure.field is not None, "Missing document pointer"
    assert not caught.value.failure.field, "Expected document error"


def test_invalid_version(snapshot: syrupy.SnapshotAssertion) -> None:
    """A version error states the complete supported set without echoing input."""
    with pytest.raises(ContractError) as caught:
        decode(b"schema_version = 99")
    failure = caught.value.failure
    assert failure.field == "/schema_version", "Missing version location"
    assert failure.allowed == ("1",), "Wrong versions"
    assert dc.asdict(failure) == snapshot, "Version failure shape changed"


def test_secret_free_problem(capfd: pytest.CaptureFixture[str]) -> None:
    """Rejected data must stay out of structured errors, exceptions and streams."""
    canary = secrets.token_hex(18)
    for value in (f'bad = "{canary}"', f'bad = "{canary}'):
        with pytest.raises(ContractError) as caught:
            decode(b"schema_version = 1\n" + value.encode())
        error = caught.value
        if canary in str((error, error.failure, capfd.readouterr())):
            pytest.fail("Unsafe contract diagnostic")


@pytest.mark.parametrize(
    ("extra", "field"),
    [
        ('[health]\nlive = "relative"', "/health/live"),
        ("[storage]\npersistence_required = 1", "/storage/persistence_required"),
        ('[storage]\nwritable_paths = ["/tmp/../x"]', "/storage/writable_paths/0"),
        ('[checks]\nfixtures = ["a","a"]', "/checks/fixtures/1"),
        ('[checks]\nmigrations = ["run me"]', "/checks/migrations/0"),
        ('[checks]\nfunctional = "run"', "/checks/functional"),
        ('[environment."bad/key"]', "/environment/bad~1key"),
        ('[environment.KEY]\nsource = "unknown"', "/environment/KEY/source"),
        ('[environment.KEY]\nvalue = "bad"', "/environment/KEY/value"),
        ('[checks]\nfixtures = ["\\n"]', "/checks/fixtures/0"),
    ],
)
def test_optional_fields(extra: str, field: str) -> None:
    """Optional declarations retain strict shape and array indexes."""
    with pytest.raises(ContractError) as caught:
        decode(EXAMPLE + b"\n" + extra.encode())
    assert caught.value.failure.field == field, "Wrong optional input"


def test_minimal_contract() -> None:
    """A stateless application does not acquire a database by default."""
    minimal = EXAMPLE.split(b"[services.postgres]")[0]
    with pytest.raises(ContractError) as caught:
        decode(minimal + b'ingress_enabled="ingress.enabled"')
    expected = "/chart/bindings/ingress_host"
    assert caught.value.failure.field == expected, "Incomplete ingress accepted"
    result = decode(minimal)
    assert result.postgres is None, "Unexpected postgres service"
    assert result.cache is None, "Unexpected cache service"
    assert not result.environment, "Unexpected environment"
