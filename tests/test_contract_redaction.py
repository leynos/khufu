"""Verify rejected contract input cannot leak through diagnostics."""

import json
import secrets

import pytest
from contract_test_data import ALLOWED_FIELDS, EXAMPLE, FIXTURES, FORBIDDEN
from hypothesis import given
from hypothesis import strategies as st

from khufu.domain.contract import Contract
from khufu.schemas.contract import ContractError, decode
from khufu.schemas.contract_fields import location
from khufu.schemas.envelope import encode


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
    assert failure.allowed == tuple(sorted(ALLOWED_FIELDS[section].split())), (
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


@pytest.mark.parametrize("field", FORBIDDEN)
def test_declaration_key_priority(field: str) -> None:
    """A fixed forbidden field takes precedence over an opaque sibling."""
    key = secrets.token_hex(16)
    raw = (FIXTURES / "ghillie.toml").read_bytes()
    assert decode(raw).checks.ordered[0].identifier == "deterministic-report", (
        "Invalid fixture"
    )
    with pytest.raises(ContractError) as caught:
        decode(raw + f"{key} = true\n{field} = true\n".encode())
    failure = caught.value.failure
    assert failure.field == f"/checks/declarations/deterministic-report/{field}", (
        "Lost fixed field"
    )
    assert field not in failure.allowed, "Offered a forbidden option"
    wire = encode(failure, command="", request_id="") + "\n"
    if key in wire:
        pytest.fail("Leaked untrusted sibling")
    assert len(wire.encode()) <= 512, "Oversized error"


@given(st.binary())
def test_decode_bytes(data: bytes) -> None:
    """Arbitrary bytes must yield a contract or a structured rejection."""
    with pytest.raises(ContractError) as caught:
        decode(data + b"\xff")
    rejection = caught.value.failure
    assert rejection.code == "INVALID_CONTRACT", "Wrong decoder failure"
    assert isinstance(rejection.field, str), "Missing root pointer"
    assert not rejection.field, "Expected a document rejection"

    try:
        model = decode(data)
    except ContractError as error:
        code = error.failure.code
    else:
        assert isinstance(model, Contract), "Unexpected decode result"
        return
    assert code == "INVALID_CONTRACT", "Unexpected failure"


def test_orphan_id_redaction() -> None:
    """An ID-shaped extra key has no validated application reference."""
    key = secrets.token_hex(16)
    raw = (FIXTURES / "ghillie.toml").read_bytes()
    with pytest.raises(ContractError) as caught:
        decode(raw + f"[checks.declarations.{key}]".encode())
    failure = caught.value.failure
    if key in encode(failure, command="", request_id=""):
        pytest.fail("Leaked unreferenced check ID")
    assert failure.field == "/checks/declarations", "Wrong table"
    assert not failure.allowed, "Exposed user-defined alternatives"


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
    assert failure.allowed == tuple(sorted(ALLOWED_FIELDS[""].split())), (
        "Invalid baseline"
    )
    assert marker not in encode(failure, command="app.get", request_id="probe"), (
        "Leaked unknown key"
    )
