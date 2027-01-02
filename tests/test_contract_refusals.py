"""Reject invalid application declarations and guard the discovery boundary.

Exercise the public decoder against the Corbusier example. Check the exact
field and local alternatives. Discovery must leave wire diagnostics to the
schema and report inaccessible inputs without exposing consumer paths.
"""

import ast
import dataclasses as dc
import typing as typ
from unittest import mock

import pytest
from hypothesis import given
from hypothesis import strategies as st

from khufu.adapters.contract import Checkout
from khufu.application import contract as discovery
from khufu.application._discovery import check_inputs
from khufu.domain import contract as model
from khufu.domain.contract import UnavailableInputError
from khufu.ports.contract import ContractSource, SourceError
from khufu.schemas.contract import ContractError, decode, decode_requirements
from khufu.schemas.contract_fields import reject_input
from tests import import_boundaries as rules
from tests.test_application_contract import EXAMPLE
from tests.test_import_boundaries import PACKAGE

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from pathlib import Path


@pytest.mark.parametrize(
    ("old", "new", "pointer", "allowed"),
    [
        ("1Gi", "1GB", "/services/postgres/storage", ()),
        ("1Gi", "0Gi", "/services/postgres/storage", ()),
        ('application = "corbusier"', 'application = "X"', "/application", ()),
        (
            'database = "corbusier"',
            'database = "x.y"',
            "/services/postgres/database",
            (),
        ),
        ('owner = "corbusier"', 'owner = "-owner"', "/services/postgres/owner", ()),
        ('"redis"', '"http"', "/services/cache/client_protocol", ("redis",)),
        (
            "postgresql-uri",
            "redis-uri",
            "/environment/DATABASE_URL/codec",
            ("postgresql-asyncpg-uri", "postgresql-uri"),
        ),
        ("image.tag", "image..tag", "/chart/bindings/image_tag", ()),
        ("image.pullPolicy", "image.", "/chart/bindings/image_pull_policy", ()),
        ("existingSecretName", ".secret", "/chart/bindings/application_secret", ()),
        ('"charts/corbusier"', '"/chart"', "/chart/path", ()),
        ('"charts/corbusier"', '"a/../chart"', "/chart/path", ()),
    ],
)
def test_invalid_declaration(
    old: str, new: str, pointer: str, allowed: tuple[str, ...]
) -> None:
    """Changing one valid leaf must reject that leaf with its exact alternatives."""
    assert EXAMPLE.count(old.encode()) == 1, "Mutation must affect a single field"
    with pytest.raises(ContractError) as caught:
        decode(EXAMPLE.replace(old.encode(), new.encode()))
    failure = caught.value.failure
    assert failure.field == pointer, "Wrong contract location"
    assert failure.allowed == allowed, "Wrong local alternatives"


@pytest.mark.parametrize("field", ["ingress_enabled", "ingress_host"])
def test_invalid_ingress(field: str) -> None:
    """Even a complete pair requires two valid dotted paths."""
    marker = b"[chart.bindings]\n"
    pair = b'ingress_enabled = "net.on"\ningress_host = "net.host"\n'
    baseline = EXAMPLE.replace(marker, marker + pair)
    assert decode(baseline).chart.bindings.ingress_host == "net.host", "Invalid pair"
    prefix = f'{field} = "net.'.encode()
    with pytest.raises(ContractError) as caught:
        decode(baseline.replace(prefix, prefix + b"."))
    assert caught.value.failure.field == f"/chart/bindings/{field}", "Wrong binding"
    assert not caught.value.failure.allowed, "Invented binding alternatives"


def _policy_imports(node: ast.Import | ast.ImportFrom) -> tuple[str, ...]:
    """Resolve actual dependencies, including aliased imports.

    Returns
    -------
    tuple[str, ...]
        Qualified names such as khufu.schemas.contract.decode.
    """
    targets = rules._targets(node, "khufu.application")
    if isinstance(node, ast.ImportFrom) and len(targets) == 1:
        return tuple(f"{targets[0]}.{alias.name}" for alias in node.names)
    return targets


@pytest.mark.parametrize("filename", ["contract.py", "_discovery.py"])
def test_discovery_imports(filename: str) -> None:
    """Allow pure schema operations but forbid selecting a protocol failure."""
    source = (PACKAGE / "application" / filename).read_text(encoding="utf-8")
    allowed = {
        "khufu.schemas.contract.decode_requirements",
        "khufu.schemas.contract_fields.reject_input",
    }
    imports = {
        target
        for node in ast.walk(ast.parse(source))
        if isinstance(node, ast.Import | ast.ImportFrom)
        for target in _policy_imports(node)
        if target.startswith("khufu.schemas")
    }
    assert imports == (allowed if filename == "contract.py" else set()), (
        "Discovery imported a protocol detail"
    )


def test_unavailable_overlay(tmp_path: Path) -> None:
    """Locate a missing overlay by role without retaining the rejected path."""
    (tmp_path / ".khufu.toml").write_bytes(EXAMPLE)
    (tmp_path / "Dockerfile").touch()
    (tmp_path / "charts/corbusier").mkdir(parents=True)
    with pytest.raises(UnavailableInputError) as caught:
        check_inputs(Checkout(tmp_path), decode_requirements)
    assert caught.value.field == ("chart", "values", "0"), "Wrong input role"
    assert not hasattr(caught.value, "failure"), "Premature wire translation"


@pytest.mark.parametrize(
    "construct",
    [
        lambda c: model.Postgres("db", "app", instances=True, storage="1Gi"),
        lambda c: model.Postgres("db", "app", 0, "1Gi"),
        lambda c: model.Postgres("db", "app", 1, "0Gi"),
        lambda c: model.Postgres("db", "app", 1, "1GB"),
        lambda c: model.Postgres("bad.db", "app", 1, "1Gi"),
        lambda c: model.Postgres("db", "-app", 1, "1Gi"),
        lambda c: model.Cache("http", "single-primary"),
        lambda c: model.Cache("redis", "cluster"),
        lambda c: model.Variable("DB", "postgres.application-uri", "redis-uri"),
        lambda c: model.Variable("db", "cache.application-uri", "redis-uri"),
        lambda c: model.Variable("DB", "unknown", "redis-uri"),
        lambda c: model.Health("/live", "/x/%2e%2e"),
        lambda c: model.Image("/absolute", "Dockerfile"),
        lambda c: model.Image(".", "../outside"),
        lambda c: model.Storage(("/data",), persistence_required=1),
        lambda c: model.Storage(("relative",), persistence_required=False),
        lambda c: model.Storage(("/data", "/data"), persistence_required=False),
        lambda c: model.Checks((), (), ("shell command",)),
        lambda c: dc.replace(c.chart, values=("../outside",)),
        lambda c: dc.replace(c.chart, path="/outside"),
        lambda c: dc.replace(c.chart.bindings, image_tag="invalid..tag"),
        lambda c: dc.replace(c.chart.bindings, ingress_enabled="net.on"),
        lambda c: dc.replace(c, application="A"),
        lambda c: dc.replace(c, application=42),
        lambda c: dc.replace(c.image, context=None),
        lambda c: dc.replace(c.image, dockerfile=b"Dockerfile"),
        lambda c: dc.replace(c.chart, path=False),
        lambda c: dc.replace(c.chart, values=([],)),
        lambda c: dc.replace(c.chart.bindings, image_repository=None),
        lambda c: dc.replace(c.chart.bindings, ingress_enabled=1, ingress_host="a"),
        lambda c: dc.replace(c.postgres, owner=[]),
        lambda c: dc.replace(c.postgres, storage=1),
        lambda c: dc.replace(c.cache, client_protocol={}),
        lambda c: dc.replace(c.cache, topology=[]),
        lambda c: dc.replace(c.environment[0], name=1),
        lambda c: dc.replace(c.environment[0], source=[]),
        lambda c: dc.replace(c.environment[0], codec=False),
        lambda c: dc.replace(c.health, live=1),
        lambda c: dc.replace(c.checks, migrations=(None,)),
        lambda c: dc.replace(c.checks, fixtures=({},)),
        lambda c: dc.replace(c.checks, functional=None),
        lambda c: dc.replace(c.storage, writable_paths=(False,)),
        lambda c: dc.replace(c.storage, writable_paths=([],)),
        lambda c: dc.replace(c, schema_version=True),
        lambda c: dc.replace(c, image=c.chart),
        lambda c: dc.replace(c, chart=None),
        lambda c: dc.replace(c.chart, bindings=None),
        lambda c: dc.replace(c, health=c.storage),
        lambda c: dc.replace(c, checks=None),
        lambda c: dc.replace(c, storage=c.health),
        lambda c: dc.replace(c, postgres=True),
        lambda c: dc.replace(c, cache=c.postgres),
        lambda c: dc.replace(c, environment=(), postgres=c.cache),
        lambda c: dc.replace(c, environment=(), cache=True),
        lambda c: dc.replace(c, environment=(None,)),
        lambda c: dc.replace(c, postgres=None),
        lambda c: dc.replace(c, environment=c.environment * 2),
    ],
)
def test_direct_construction(
    construct: cabc.Callable[[model.Contract], object],
) -> None:
    """Reject invalid replacements even when the caller bypasses TOML."""
    valid = decode(EXAMPLE)
    with pytest.raises(ValueError, match=r"^Invalid application requirement$"):
        construct(valid)


@given(names=st.permutations(["API_KEY", "CACHE", "DATABASE_URL", "ZONE"]))
def test_environment_order(names: list[str]) -> None:
    """The same bindings must compare equal regardless of construction order."""
    decoded = decode(EXAMPLE)
    bindings = tuple(dc.replace(decoded.environment[0], name=name) for name in names)
    direct = dc.replace(decoded, environment=bindings)
    canonical = dc.replace(decoded, environment=bindings[::-1])
    assert direct == canonical, "Construction order changed the contract"
    assert [v.name for v in direct.environment] == sorted(names), "Wrong order"


def test_path_roles() -> None:
    """Distinguish mount targets from application inputs after construction.

    The type checker enforces the assert_type calls, because make typecheck
    covers the tests. Only the spelling checks run here.
    """
    contract = decode(EXAMPLE)
    typ.assert_type(contract.chart.path, model.CheckoutPath)
    typ.assert_type(contract.image.context, model.CheckoutPath)
    typ.assert_type(contract.chart.values[0], model.CheckoutPath)
    mounts = model.Storage(("/data",), persistence_required=True)
    typ.assert_type(mounts.writable_paths[0], model.ContainerPath)
    assert mounts.writable_paths == ("/data",), "Changed mount spelling"
    assert contract.chart.path == "charts/corbusier", "Changed input spelling"


def test_unavailable_source() -> None:
    """A refused read cannot reach reference checks or select a wire failure."""
    source = mock.create_autospec(ContractSource, instance=True, spec_set=True)
    source.read.configure_mock(side_effect=SourceError())
    with pytest.raises(UnavailableInputError) as caught:
        check_inputs(source, decode_requirements)
    source.read.assert_called_once_with()
    source.require.assert_not_called()
    assert caught.value.field == (), "Wrong declaration location"
    assert not hasattr(caught.value, "failure"), "Premature wire translation"


@pytest.mark.parametrize(
    ("data", "expected"),
    [
        (b"\xff", ()),
        (
            EXAMPLE.replace(b"postgresql-uri", b"redis-uri"),
            ("environment", "DATABASE_URL", "codec"),
        ),
    ],
    ids=["encoding", "codec"],
)
def test_invalid_discovery(data: bytes, expected: tuple[str, ...]) -> None:
    """Reject before checking references and retain the original public failure."""
    source = mock.create_autospec(ContractSource, instance=True, spec_set=True)
    source.read.configure_mock(return_value=data)
    with pytest.raises(model.InvalidDeclarationError) as caught:
        check_inputs(source, decode_requirements)
    source.read.assert_called_once_with()
    source.require.assert_not_called()
    assert not hasattr(caught.value, "failure"), "Premature wire translation"
    assert caught.value.__context__ is None, "Leaked decoder context"
    assert caught.value.field == expected, "Wrong domain field location"
    with pytest.raises(ContractError) as public:
        discovery.discover(source)
    assert public.value.failure.code == "INVALID_CONTRACT", "Changed classification"
    assert public.value.failure.field == "".join("/" + part for part in expected), (
        "Lost location"
    )
    alternatives = ("postgresql-asyncpg-uri", "postgresql-uri") if expected else ()
    assert public.value.failure.allowed == alternatives, "Changed local alternatives"
    source.require.assert_not_called()


def test_discovery_field_escaping() -> None:
    """Preserve empty keys and literal escape sequences across the schema edge."""
    error = ContractError("/a~01b//~1", ("beta", "alpha"))
    assert error.reason.field == ("a~1b", "", "/"), "Incorrect pointer decoding"
    assert error.reason.allowed == ("alpha", "beta"), "Alternatives lost ordering"
    with pytest.raises(ContractError) as mapped:
        reject_input(error.reason)
    assert mapped.value.failure == error.failure, "Changed wire diagnostic"


def test_discovery_checks_decoded_inputs() -> None:
    """Check only the references returned by the supplied decoder."""
    source = mock.create_autospec(ContractSource, instance=True, spec_set=True)
    source.read.configure_mock(return_value=b"opaque")
    contract = decode(EXAMPLE)
    decoder = mock.Mock(return_value=contract)
    assert check_inputs(source, decoder) is contract, "Replaced validated contract"
    decoder.assert_called_once_with(b"opaque")
    expected = [
        mock.call(".", directory=True),
        mock.call("Dockerfile", directory=False),
        mock.call("charts/corbusier", directory=True),
        mock.call("charts/corbusier/values.local.yaml", directory=False),
    ]
    assert source.require.call_args_list == expected, "Skipped or reordered references"
