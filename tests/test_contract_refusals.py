"""Reject invalid application declarations and guard the discovery boundary.

Exercise the public decoder against the Corbusier example. Check the exact
field and local alternatives. Discovery must leave wire diagnostics to the
schema and report inaccessible inputs without exposing consumer paths.
"""

import ast
import typing as typ

import pytest

from khufu.adapters.contract import Checkout
from khufu.application import contract as discovery
from khufu.domain.contract import UnavailableInputError
from khufu.schemas.contract import ContractError, decode
from tests import import_boundaries as rules
from tests.test_application_contract import EXAMPLE
from tests.test_import_boundaries import PACKAGE

if typ.TYPE_CHECKING:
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


def test_discovery_imports() -> None:
    """Allow pure schema operations but forbid selecting a protocol failure."""
    source = (PACKAGE / "application/contract.py").read_text(encoding="utf-8")
    allowed = {
        "khufu.schemas.contract.decode",
        "khufu.schemas.contract_fields.reject_input",
    }
    imports = {
        target
        for node in ast.walk(ast.parse(source))
        if isinstance(node, ast.Import | ast.ImportFrom)
        for target in _policy_imports(node)
        if target.startswith("khufu.schemas")
    }
    assert imports <= allowed, "Discovery imported a protocol detail"


def test_unavailable_overlay(tmp_path: Path) -> None:
    """Locate a missing overlay by role without retaining the rejected path."""
    (tmp_path / ".khufu.toml").write_bytes(EXAMPLE)
    (tmp_path / "Dockerfile").touch()
    (tmp_path / "charts/corbusier").mkdir(parents=True)
    with pytest.raises(UnavailableInputError) as caught:
        discovery._discover(Checkout(tmp_path))
    assert caught.value.field == ("chart", "values", "0"), "Wrong input role"
    assert not hasattr(caught.value, "failure"), "Premature wire translation"
