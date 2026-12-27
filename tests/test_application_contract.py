"""Test the closed v1 schema against real consumer distinctions and injected drift."""

import dataclasses as dc
import json
import secrets
import typing as typ
from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import strategies as st

from khufu.schemas.contract import ContractError, decode
from khufu.schemas.contract_fields import checkout_path, health_path, location
from khufu.schemas.envelope import Exit, encode

if typ.TYPE_CHECKING:
    import syrupy

FIXTURES = Path(__file__).parent / "fixtures/contracts"
EXAMPLE = (FIXTURES / "corbusier.toml").read_bytes()
_MINIMAL = EXAMPLE.split(b"[services.postgres]")[0]
FORBIDDEN = (
    "cluster_engine",
    "kind",
    "operator",
    "chart_version",
    "raw_manifest",
    "controller_image",
    "readiness_algorithm",
    "lifecycle_hook",
)


def test_design_example() -> None:
    """Preserve both service requirements and the matching environment codecs."""
    model = decode(EXAMPLE)
    assert model.application == "corbusier", "Incorrect app"
    assert model.postgres is not None, "Missing database"
    assert model.postgres.instances == 1, "Missing database"
    assert model.postgres.database == "corbusier", "Wrong database"
    assert model.postgres.owner == "corbusier", "Wrong owner"
    assert model.postgres.storage == "1Gi", "Wrong allocation"
    assert model.cache is not None, "Missing cache"
    assert model.cache.topology == "single-primary", "Missing cache"
    assert model.cache.client_protocol == "redis", "Wrong cache protocol"
    assert model.storage.persistence_required is False, "Implied persistence"
    bindings = model.chart.bindings
    assert bindings.image_repository == "image.repository", "Wrong repository key"
    assert bindings.image_tag == "image.tag", "Wrong tag key"
    assert bindings.image_pull_policy == "image.pullPolicy", "Wrong policy key"
    assert model.environment[1].codec == "redis-uri", "Wrong cache codec"
    assert not model.storage.writable_paths, "Invented writable path"


_ALLOWED = {
    "": (
        "schema_version application image chart services "
        "environment health checks storage"
    ),
    "image": "context dockerfile",
    "chart": "path values bindings",
    "chart.bindings": (
        "image_repository image_tag image_pull_policy "
        "application_secret ingress_enabled ingress_host"
    ),
    "services": "postgres cache",
    "services.postgres": "database owner instances storage",
    "services.cache": "client_protocol topology",
    "environment.DATABASE_URL": "source codec",
    "health": "live ready",
    "storage": "writable_paths persistence_required",
    "checks": "migrations fixtures functional",
}
_OPTIONAL = {
    "health": 'ready = "/ready"',
    "storage": 'writable_paths = ["/tmp"]',
    "checks": 'functional = ["report"]',
}


@given(
    st.tuples(st.sampled_from(FORBIDDEN), st.sampled_from(tuple(_ALLOWED))),
    st.from_regex(r"app[a-z0-9]{1,10}", fullmatch=True),
    st.integers(min_value=1, max_value=5),
    st.sets(st.sampled_from(tuple(_OPTIONAL))),
)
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
    expected = tuple(sorted(_ALLOWED[table].split()))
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
    """Identify the absent binding whichever half of the pair is supplied."""
    with pytest.raises(ContractError) as caught:
        decode(_MINIMAL + f'{present} = "network.switch"'.encode())
    expected = f"/chart/bindings/{missing}"
    assert caught.value.failure.field == expected, "Wrong missing binding"


def test_complete_ingress() -> None:
    """Preserve both application-defined paths in their respective roles."""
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


@pytest.mark.parametrize(
    "section", ["", "image", "services.postgres", "environment.DATABASE_URL"]
)
@pytest.mark.parametrize("prefix", ["canary", "operator_", "a~/b"])
def test_unknown_key_redaction(section: str, prefix: str) -> None:
    """Even a syntactically valid identifier can contain rejected input."""
    key = prefix + secrets.token_hex(8)
    marker = f"[{section}]\n".encode() if section else b""
    injection = f'"{key}" = true\n'.encode()
    source = EXAMPLE.replace(marker, marker + injection, 1)
    with pytest.raises(ContractError) as caught:
        decode(source)
    failure = caught.value.failure
    wire = encode(failure, command="app.get", request_id="probe")
    if key in wire or key.replace("~", "~0").replace("/", "~1") in wire:
        pytest.fail("Serialized diagnostic exposed a rejected key")
    expected = "/" + section.replace(".", "/") if section else ""
    assert failure.field == expected, "Lost known parent location"
    assert failure.allowed == tuple(sorted(_ALLOWED[section].split())), (
        "Wrong alternatives"
    )


@pytest.mark.parametrize("section", ["", "services.postgres"])
def test_infrastructure_key_priority(section: str) -> None:
    """A fixed forbidden field identifies the defect even next to an unknown key."""
    marker = f"[{section}]\n".encode() if section else b""
    additions = b"aaa_private = true\noperator = true\n"
    with pytest.raises(ContractError) as caught:
        decode(EXAMPLE.replace(marker, marker + additions, 1))
    failure = caught.value.failure
    expected = "/services/postgres/operator" if section else "/operator"
    assert failure.field == expected, "Lost known infrastructure pointer"
    wire = encode(failure, command="app.get", request_id="probe")
    assert "aaa_private" not in wire, "Reflected an untrusted key"


@given(st.binary())
def test_decode_bytes(data: bytes) -> None:
    """An invalid UTF-8 byte after any prefix must fail at the document root."""
    with pytest.raises(ContractError) as caught:
        decode(data + b"\xff")
    failure = caught.value.failure
    assert failure.code == "INVALID_CONTRACT", "Wrong decoder failure"
    assert isinstance(failure.field, str), "Missing root pointer"
    assert not failure.field, "Expected a document rejection"


@given(st.text())
def test_pointer_and_redaction(key: str) -> None:
    """Escape trusted locations losslessly and discard unknown keys entirely."""
    pointer = location("/chart", key)
    prefix, token = pointer.rsplit("/", 1)
    assert prefix == "/chart", "Unexpected pointer segment"
    assert token.replace("~1", "/").replace("~0", "~") == key, "Lossy escape"
    marker = "private_unknown_"
    quoted = (
        json.dumps(marker + key, ensure_ascii=False).replace("\x7f", r"\u007f").encode()
    )
    with pytest.raises(ContractError) as caught:
        decode(quoted + b" = true\n" + EXAMPLE)
    failure = caught.value.failure
    assert isinstance(failure.field, str), "Missing parent pointer"
    assert not failure.field, "Unknown key escaped its parent"
    assert failure.allowed == tuple(sorted(_ALLOWED[""].split())), "Invalid baseline"
    assert marker not in encode(failure, command="app.get", request_id="probe"), (
        "Leaked unknown key"
    )


@given(
    st.lists(
        st.sampled_from([
            "a",
            ".",
            "..",
            "%20",
            "%2e.",
            "%2f..",
            "?",
            "#",
            " ",
            "%",
            "%ZZ",
            "",
        ]),
        min_size=1,
        max_size=10,
    )
)
def test_path_grammars(parts: list[str]) -> None:
    """HTTP escapes and query delimiters have no special checkout meaning."""
    relative = "/".join(["app", *parts, "end"])
    endpoint = "/" + relative
    valid_checkout = ".." not in parts
    valid_endpoint = set(parts) <= {"a", ".", "%20", ""}
    assert checkout_path(relative) == valid_checkout, "Wrong checkout grammar"
    assert not checkout_path(endpoint), "Accepted absolute checkout path"
    assert health_path(endpoint) == valid_endpoint, "Wrong HTTP grammar"
    assert not health_path(relative), "Accepted relative HTTP path"
    if valid_checkout:
        model = decode(
            EXAMPLE.replace(b'context = "."', f'context = "{relative}"'.encode())
        )
        assert model.image.context == relative, "Rewrote checkout spelling"
    if valid_endpoint:
        model = decode(EXAMPLE + f'\n[health]\nlive = "{endpoint}"'.encode())
        assert model.health.live == endpoint, "Rewrote endpoint spelling"


def test_ordered_checks() -> None:
    """Preserve each check sequence even when declaration order differs."""
    checks = decode(
        EXAMPLE
        + b"""
[checks]
functional = ["search", "create"]
fixtures = ["seed", "accounts"]
migrations = ["upgrade", "backfill"]
"""
    ).checks
    assert checks.migrations == ("upgrade", "backfill"), "Wrong migration sequence"
    assert checks.fixtures == ("seed", "accounts"), "Wrong fixture sequence"
    assert checks.functional == ("search", "create"), "Wrong functional sequence"
