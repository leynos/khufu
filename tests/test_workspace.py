"""Protect exact toolchain identity, strict workspace fields and safe diagnostics.

Exercise khufu.schemas.workspace and khufu.domain.workspace together.
Check canonical pins, accepted identifiers and the public error vocabulary
without opening consumer checkouts or exposing rejected inputs.
"""

import dataclasses as dc
import json
import re
import secrets
import typing as typ

import pytest
from hypothesis import given
from hypothesis import strategies as st

from khufu.domain.workspace import (
    ApplicationMismatchError,
    MissingIdentityError,
    PinMismatchError,
    Toolchain,
    UnavailableWorkspaceError,
)
from khufu.schemas import workspace
from khufu.schemas.envelope import Exit, encode

if typ.TYPE_CHECKING:
    import syrupy

PIN = Toolchain("khufu-cli", "0.1.0", "a" * 64, "b" * 64)


def document(pin: Toolchain = PIN, mappings: str = 'episodic = "../episodic"') -> bytes:
    """Render a test pin separately from the caller's selection.

    Returns
    -------
    bytes
        A version 1 document.
    """
    return f"""schema_version = 1

[toolchain]
distribution = "{pin.distribution}"
version = "{pin.version}"
wheel_sha256 = "{pin.wheel_sha256}"
release_lock_sha256 = "{pin.release_lock_sha256}"

[applications]
{mappings}
""".encode()


@pytest.mark.parametrize(
    "version",
    [
        "latest",
        "*",
        "1.2.*",
        ">=1.2.3",
        "v1.2.3",
        "1.02.3",
        "1.2.3rc",
        "1.2.3rc01",
        "1.2.3+local",
        "1.2.3 ",
        "\uff11.2.3",
        "https://example.com",
    ],
)
def test_non_exact(version: str) -> None:
    """Floating or non-canonical versions fail before identity comparison."""
    _reject_version(version)


def _reject_version(version: str) -> None:
    """Require the public pin error for an invalid version spelling."""
    with pytest.raises(workspace.WorkspaceError) as caught:
        workspace.decode(document().replace(b"0.1.0", version.encode()))
    problem = caught.value.failure
    assert problem.code == "INVALID_TOOLCHAIN_PIN", "Wrong invalid pin code"
    assert problem.field == "/toolchain/version", "Wrong version location"
    assert problem.exit == Exit.INVALID_INPUT, "Wrong syntax exit"


@given(
    st.tuples(st.integers(0, 999), st.integers(0, 999), st.integers(0, 999)),
    st.one_of(st.just(""), st.integers(min_value=0).map(lambda n: f"rc{n}")),
)
def test_exact_version(parts: tuple[int, int, int], suffix: str) -> None:
    """An explicitly selected candidate keeps the complete version spelling."""
    version = ".".join(map(str, parts)) + suffix
    pin = dc.replace(PIN, version=version)
    assert workspace.decode(document(pin)).toolchain == pin, "Exact version changed"


@given(st.binary(min_size=32, max_size=32))
def test_hash_case(value: bytes) -> None:
    """Digest normalization is idempotent and preserves the independent lock."""
    digest = value.hex()
    raw = document().replace(PIN.wheel_sha256.encode(), digest.upper().encode())
    pin = workspace.decode(raw).toolchain
    assert pin.wheel_sha256 == digest, "Wrong wheel bytes"
    assert pin.release_lock_sha256 == PIN.release_lock_sha256, "Lock was overwritten"
    assert workspace.decode(document(pin)).toolchain == pin, (
        "Non-idempotent normalization"
    )


@pytest.mark.parametrize(
    ("old", "new", "pointer"),
    [
        (b"khufu-cli", b"khufu", "/toolchain/distribution"),
        (b"a" * 64, b"a" * 63, "/toolchain/wheel_sha256"),
        (b"b" * 64, b"z" * 64, "/toolchain/release_lock_sha256"),
        (b"schema_version = 1", b"schema_version = true", "/schema_version"),
        (b"schema_version = 1", b"schema_version = 2", "/schema_version"),
        (b"[applications]", b'[applications]\n"bad~/"="x"', "/applications"),
        (b'episodic = "../episodic"', b"", "/applications"),
        (b'"../episodic"', b"false", "/applications/episodic"),
        (b'"../episodic"', b'""', "/applications/episodic"),
        (b"[toolchain]", b"[toolchain]\nsource = 1", "/toolchain"),
        (b"[toolchain]", b"source = 1\n[toolchain]", ""),
        (b"[toolchain]", b"[toolchain]\nversion = 1", ""),
        (b"[toolchain]", b"\xff", ""),
    ],
)
def test_invalid_document(old: bytes, new: bytes, pointer: str) -> None:
    """Reject malformed input with an exact escaped field pointer."""
    with pytest.raises(workspace.WorkspaceError) as caught:
        workspace.decode(document().replace(old, new))
    assert caught.value.failure.field == pointer, "Wrong malformed input location"


def test_rejected_value(
    snapshot: syrupy.SnapshotAssertion, capfd: pytest.CaptureFixture[str]
) -> None:
    """A rejected value cannot reach diagnostics or output."""
    secret = secrets.token_hex(18)
    with pytest.raises(workspace.WorkspaceError) as caught:
        workspace.decode(document().replace(b"khufu-cli", secret.encode()))
    out, err = capfd.readouterr()
    error = caught.value
    if any(secret in text for text in (out, err, str(error), repr(error.failure))):
        pytest.fail("Unsafe pin diagnostic")
    assert error.failure.allowed == ("khufu-cli",), "Wrong distribution alternatives"
    assert dc.asdict(error.failure) == snapshot, "Distribution error changed"


@pytest.mark.parametrize(
    ("section", "pattern"),
    [
        (section, pattern)
        for section in ("applications", "toolchain", "")
        for pattern in ("{}!", "/home/{}/checkout", "../{}/~user", "probe{}")
        if section != "applications" or pattern != "probe{}"
    ],
)
def test_sensitive_keys(section: str, pattern: str) -> None:
    """Invalid names must not expose a generated value or a checkout path."""
    secret = secrets.token_hex(18)
    key = pattern.format(secret)
    entry = f'"{key}" = "value"\n'.encode()
    marker = f"[{section}]\n".encode()
    data = document().replace(marker, marker + entry) if section else entry + document()
    with pytest.raises(workspace.WorkspaceError) as caught:
        workspace.decode(data)
    error = caught.value
    wire = encode(error.failure, command="app get", request_id="probe")
    if any(secret in text for text in (repr(error.failure), wire, str(error))):
        pytest.fail("Unsafe workspace key diagnostic")
    expected = f"/{section}" if section else ""
    assert error.failure.field == expected, "Expected the containing table"


@pytest.mark.parametrize(
    ("error", "code", "pointer", "status"),
    [
        (
            MissingIdentityError(),
            "MISSING_TOOLCHAIN_IDENTITY",
            "/toolchain",
            Exit.INVALID_INPUT,
        ),
        (
            PinMismatchError("version"),
            "TOOLCHAIN_PIN_MISMATCH",
            "/toolchain/version",
            Exit.CONFLICT,
        ),
        (
            ApplicationMismatchError("other"),
            "APPLICATION_ID_MISMATCH",
            "/applications/other",
            Exit.CONFLICT,
        ),
        (UnavailableWorkspaceError(), "INVALID_WORKSPACE", "", Exit.INVALID_INPUT),
        (
            UnavailableWorkspaceError("demo"),
            "INVALID_WORKSPACE",
            "/applications/demo",
            Exit.INVALID_INPUT,
        ),
    ],
)
def test_inspection_failure(
    error: MissingIdentityError
    | PinMismatchError
    | ApplicationMismatchError
    | UnavailableWorkspaceError,
    code: str,
    pointer: str,
    status: Exit,
) -> None:
    """Preserve the public diagnostic while keeping policy transport-independent."""
    failure = workspace.inspection_failure(error)
    assert (failure.code, failure.field, failure.exit) == (code, pointer, status), (
        "Changed workspace diagnostic"
    )
    assert failure.message == "Workspace validation failed", "Changed public message"


@given(
    st.integers(min_value=0),
    st.sampled_from(("0{}.2.3", "1.2.3rc0{}", "1.2.3b{}", "1.2.3.post{}")),
)
def test_noncanonical_version(number: int, pattern: str) -> None:
    """Leading zeroes and unsupported suffixes never identify exact releases."""
    _reject_version(pattern.format(number))


@given(st.one_of(st.text(), st.from_regex(r"[a-z0-9][a-z0-9_-]*", fullmatch=True)))
def test_mapping_identifier(name: str) -> None:
    """Quoted keys use the same grammar as bare application identifiers."""
    key = json.dumps(name, ensure_ascii=False).replace("\x7f", "\\u007f")
    data = document(mappings=f'{key} = "../checkout"')
    if re.fullmatch(r"[a-z0-9][a-z0-9_-]*", name):
        assert workspace.decode(data).applications == ((name, "../checkout"),), (
            "Valid identifier was rewritten"
        )
    else:
        with pytest.raises(workspace.WorkspaceError) as caught:
            workspace.decode(data)
        assert caught.value.failure.field == "/applications", "Untrusted key escaped"
