"""Verify application contract decoding against consumer-specific fixtures.

The schema decoder is exercised for closed tables, stable field errors, and
read-only path containment without importing consumer code.
"""

import dataclasses as dc
import json
import secrets
import typing as typ

import pytest
from contract_test_data import ALLOWED_FIELDS, EXAMPLE, FORBIDDEN
from hypothesis import example, given
from hypothesis import strategies as st

from khufu.schemas.contract import ContractError, decode
from khufu.schemas.envelope import Exit, encode

if typ.TYPE_CHECKING:
    import syrupy

_MINIMAL = EXAMPLE.split(b"[services.postgres]")[0]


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


_OPTIONAL = {
    "health": 'ready = "/ready"',
    "storage": 'writable_paths = ["/tmp"]',
    "checks": """functional = ["report"]

[checks.declarations.report]
category = "functional"
dependencies = []
executor = "job"
deadline_seconds = 90
required = true
result_schema = "json-v1"
artefacts = ["report"]
""",
}


@given(
    st.tuples(st.sampled_from(FORBIDDEN), st.sampled_from(tuple(ALLOWED_FIELDS))),
    st.from_regex(r"app[a-z0-9]{1,10}", fullmatch=True),
    st.integers(min_value=1, max_value=5),
    st.sets(st.sampled_from(tuple(_OPTIONAL))),
)
@example(("cluster_engine", "checks"), "app1", 1, {"checks"})
def test_forbidden_fields(
    injection_site: tuple[str, str], name: str, count: int, sections: set[str]
) -> None:
    """Require a valid generated baseline and exact local alternatives on rejection."""
    field, table = injection_site
    text = EXAMPLE.decode().replace("corbusier", name)
    text = text.replace("instances = 1", f"instances = {count}")
    text = text.replace("[services.postgres]", "[services]\n[services.postgres]")
    for section in sorted(sections | {table}):
        if section in _OPTIONAL:
            text += f"\n[{section}]\n{_OPTIONAL[section]}\n"
    assert decode(text.encode()).application == name, "Baseline invalid"
    injection = f'"{field}" = true\n'
    marker = f"[{table}]\n"
    source = text.replace(marker, marker + injection) if table else injection + text
    with pytest.raises(ContractError) as caught:
        decode(source.encode())
    problem = caught.value.failure
    prefix = "/" + table.replace(".", "/") if table else ""
    assert problem.field == f"{prefix}/{field}", "Missing forbidden field"
    expected = tuple(sorted(ALLOWED_FIELDS[table].split()))
    assert problem.allowed == expected, "Wrong local alternatives"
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
        rendered = encode(error.failure, command="app get", request_id="probe")
        assert json.loads(rendered)["error"]["code"] == "INVALID_CONTRACT", (
            "Invalid JSON"
        )
        if canary in str((error, error.failure, rendered, capfd.readouterr())):
            pytest.fail("Unsafe contract diagnostic")


@pytest.mark.parametrize(
    ("extra", "field"),
    [
        ('[health]\nlive = "relative"', "/health/live"),
        ("[storage]\npersistence_required = 1", "/storage/persistence_required"),
        ('[storage]\nwritable_paths = ["/tmp/../x"]', "/storage/writable_paths/0"),
        ('[storage]\nwritable_paths = ["tmp"]', "/storage/writable_paths/0"),
        ('[checks]\nfixtures = ["a","a"]', "/checks/fixtures/1"),
        ('[checks]\nmigrations = ["run me"]', "/checks/migrations/0"),
        ('[checks]\nfunctional = "run"', "/checks/functional"),
        ('[environment."bad/key"]', "/environment"),
        ('[environment.KEY]\nsource = "unknown"', "/environment/KEY/source"),
        ('[environment.KEY]\nvalue = "bad"', "/environment/KEY"),
        ('[checks]\nfixtures = ["\\n"]', "/checks/fixtures/0"),
    ],
)
def test_optional_fields(extra: str, field: str) -> None:
    """Optional declarations retain strict shape and array indexes."""
    with pytest.raises(ContractError) as caught:
        decode(EXAMPLE + b"\n" + extra.encode())
    assert caught.value.failure.field == field, "Wrong optional input"


@pytest.mark.parametrize(
    ("present", "missing"),
    [("ingress_enabled", "ingress_host"), ("ingress_host", "ingress_enabled")],
)
def test_incomplete_ingress(present: str, missing: str) -> None:
    """Identify the missing binding whichever half of the pair is supplied."""
    with pytest.raises(ContractError) as caught:
        decode(_MINIMAL + f'{present} = "network.switch"'.encode())
    assert caught.value.failure.field == f"/chart/bindings/{missing}", (
        "Wrong absent binding"
    )


def test_complete_ingress() -> None:
    """Preserve application-defined enabled and hostname value paths."""
    bindings = decode(
        _MINIMAL
        + b'ingress_enabled = "network.enabled"\n'
        + b'ingress_host = "network.hostname"\n'
    ).chart.bindings
    assert bindings.ingress_enabled == "network.enabled", "Lost ingress switch"
    assert bindings.ingress_host == "network.hostname", "Lost ingress host"


def test_minimal_contract() -> None:
    """A stateless application does not acquire a database by default."""
    result = decode(_MINIMAL)
    assert result.chart.bindings.ingress_enabled is None, "Invented ingress switch"
    assert result.chart.bindings.ingress_host is None, "Invented ingress host"
    assert result.postgres is None, "Unexpected postgres service"
    assert result.cache is None, "Unexpected cache service"
    assert not result.environment, "Unexpected environment"


def test_ordered_checks() -> None:
    """Preserve per-category ID order with typed declarations."""
    groups = {
        "functional": ("search", "create"),
        "fixtures": ("seed", "accounts"),
        "migrations": ("upgrade", "backfill"),
    }
    rows = ["[checks]"]
    rows.extend(
        f"{category} = [{', '.join(repr(name) for name in names)}]"
        for category, names in groups.items()
    )
    for category, names in groups.items():
        for name in names:
            rows.extend([
                f"[checks.declarations.{name}]",
                f'category = "{category}"',
                "dependencies = []",
                'executor = "job"',
                "deadline_seconds = 30",
                "required = true",
                'result_schema = "json-v1"',
                "artefacts = []",
                "secret_refs = []",
            ])
    checks = decode(EXAMPLE + b"\n" + "\n".join(rows).encode()).checks
    assert checks.functional == groups["functional"], "Wrong functional order"
    assert checks.fixtures == groups["fixtures"], "Wrong fixture order"
    assert checks.migrations == groups["migrations"], "Wrong migration order"
    assert tuple(item.identifier for item in checks.ordered) == tuple(
        name
        for category in ("migrations", "fixtures", "functional")
        for name in groups[category]
    ), "Wrong typed topological order"


@pytest.mark.parametrize("key", ["live", "ready"])
@pytest.mark.parametrize(
    "path",
    [
        "//host/health",
        "/a?q",
        "/a#x",
        "/a b",
        "/x%",
        "/x%2",
        "/x%gg",
        "/a/../b",
        "/%2e%2E",
        "/a/%2E./b",
        "/a%2f..%2fb",
    ],
)
def test_invalid_health(key: str, path: str) -> None:
    """Reject URL components and encoded traversal at the individual endpoint."""
    data = EXAMPLE + f'\n[health]\n{key} = "{path}"'.encode()
    with pytest.raises(ContractError) as caught:
        decode(data)
    assert caught.value.failure.field == f"/health/{key}", "Wrong endpoint pointer"
    assert caught.value.failure.code == "INVALID_CONTRACT", "Wrong error code"


@pytest.mark.parametrize(
    "path",
    [
        "/",
        "/health/live",
        "/ready",
        "/health/ready",
        "/health",
        "/a%20b/%3F%23",
        "/a:b/@x!$&'()*+,;=",
    ],
)
def test_valid_health(path: str) -> None:
    """Keep the original escaped URL spelling in both endpoint fields."""
    health = decode(
        EXAMPLE + f'\n[health]\nlive = "{path}"\nready = "{path}"'.encode()
    ).health
    assert (health.live, health.ready) == (path, path), "Endpoint spelling changed"


def test_storage_is_not_http() -> None:
    """A container directory may contain spaces and percent characters."""
    data = EXAMPLE + b'\n[storage]\nwritable_paths = ["/data/test %"]'
    assert decode(data).storage.writable_paths == ("/data/test %",), "Wrong mount"
