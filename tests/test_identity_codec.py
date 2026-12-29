"""Check the closed creation record against independent bootstrap observations."""

import dataclasses as dc
import hashlib
import json

import pytest
from hypothesis import given
from hypothesis import strategies as st

from khufu.domain import bootstrap as b
from khufu.domain import identity_codec as codec
from tests.test_bootstrap import _ORIGIN, _SAMPLE, _both_views, _request

_BASE = b.confirm_agreement(_request(), _ORIGIN, _SAMPLE, _SAMPLE)
_FIELDS = (
    "backend.uid",
    "backend.storage",
    "backend.connection",
    "backend.local_rootless",
    "request.environment_id",
    "request.platform_digest",
    "request.configuration",
    "request.node",
    "request.fingerprint",
    "container",
    "image_id",
    "manifest",
    "marker.uid",
    "marker.ca",
    "endpoint",
    "version",
)
_DIGEST = st.binary(min_size=32, max_size=32).map(bytes.hex)
_CANARY = "invalid://CANARY!"


def _wire(field: str, value: object) -> bytes:
    """Mutate one path independently of the encoder.

    Returns
    -------
    bytes
        Canonical JSON with the indicated replacement.
    """
    data = dc.asdict(_BASE)
    data["version"] = 1
    data["request"]["fingerprint"] = _BASE.request.fingerprint
    prefix, _, name = field.rpartition(".")
    target = data[prefix] if prefix else data
    target[name] = value
    return json.dumps(data, sort_keys=True, separators=(",", ":")).encode()


def test_stable_record() -> None:
    """Changing the v1 envelope requires an explicit migration decision."""
    encoded = codec.encode(_BASE)
    assert encoded == _wire("version", 1), "Changed wire fields"
    assert (
        hashlib.sha256(encoded).hexdigest()
        == "07734f0be9a1788550b1f0d1cd4e5a7a6e8de5aebd454f08845fb840b9a67065"
    ), "Changed v1 witness"
    assert codec.decode(encoded) == _BASE, "Lost identity field"


@given(data=st.data())
def test_round_trip(data: st.DataObject) -> None:
    """Vary every independent identity component in each generated example."""
    name = data.draw(st.text("abcdef0123456789", min_size=1, max_size=49))
    owner = data.draw(st.integers(1, 2**32 - 2))
    backend = b.Backend(
        owner, data.draw(_DIGEST), data.draw(_DIGEST), local_rootless=True
    )
    record = b.Identity(
        dc.replace(_BASE.request, environment_id=name),
        backend,
        data.draw(_DIGEST),
        data.draw(_DIGEST),
        "sha256:" + data.draw(_DIGEST),
        b.Marker(data.draw(_DIGEST), str(data.draw(st.uuids()))),
        f"https://127.0.0.1:{data.draw(st.integers(1, 65535))}",
    )
    encoded = codec.encode(record)
    assert codec.decode(encoded) == record, "Projection lost identity"
    assert codec.encode(codec.decode(encoded)) == encoded, "Noncanonical encoding"


@pytest.mark.parametrize("field", _FIELDS)
@given(value=st.one_of(st.none(), st.booleans(), st.lists(st.integers(), max_size=3)))
def test_wrong_type(field: str, value: object) -> None:
    """Exercise all fields without generating a valid rootless flag."""
    if field == "backend.local_rootless" and value is True:
        value = 1
    with pytest.raises(codec.InvalidIdentityError):
        codec.decode(_wire(field, value))


@pytest.mark.parametrize("field", _FIELDS)
def test_forbidden_text(field: str) -> None:
    """Invalid grammar in any scalar position must fail without disclosure."""
    with pytest.raises(codec.InvalidIdentityError) as error:
        codec.decode(_wire(field, _CANARY))
    assert _CANARY not in str(error.value), "Reflected rejected input"


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("version", 2),
        ("version", 1.0),
        ("backend.uid", 0),
        ("backend.uid", -1),
        ("backend.local_rootless", False),
        ("request.fingerprint", "0" * 64),
        ("request.platform_digest", "0" * 64),
        ("request.node", "x" * 513),
        ("request.configuration", "x" * 8193),
        ("endpoint", "x" * 513),
        ("endpoint", "https://127.0.0.1:65536"),
        ("endpoint", "https://127.0.0.1:01"),
        ("endpoint", "https://127.0.0.1:0"),
        ("marker.extra", 1),
        ("extra", 1),
    ],
)
def test_bad_value(field: str, value: object) -> None:
    """Shape, binding and schema version are all mandatory."""
    with pytest.raises(codec.InvalidIdentityError):
        codec.decode(_wire(field, value))


def test_bad_bytes() -> None:
    """Reject alternate spellings, excessive nesting and incomplete records."""
    raw = codec.encode(_BASE)
    for candidate in (
        raw + b"\n",
        raw.decode().encode("utf-16le"),
        b"\xef\xbb\xbf" + raw,
        b"\xff",
        b"[" * 8000 + b"]" * 8000,
        raw + b" " * 16384,
        raw.replace(b'"version":1', b'"version":1,"version":1'),
        raw.replace(b'"version":1', b'"version":NaN'),
        raw.replace(b',"version":1', b""),
        raw.replace(b'"uid":', b'"uid": '),
    ):
        with pytest.raises(codec.InvalidIdentityError):
            codec.decode(candidate)


@given(st.binary(max_size=2048))
def test_malformed_suffix(suffix: bytes) -> None:
    """No suffix may extend the closed envelope, including whitespace."""
    with pytest.raises(codec.InvalidIdentityError):
        codec.decode(codec.encode(_BASE) + b" " + suffix)


@pytest.mark.parametrize(
    "record",
    [
        dc.replace(_BASE, container=_CANARY),
        dc.replace(_BASE, image_id=_CANARY),
        dc.replace(_BASE, manifest=_CANARY),
        dc.replace(_BASE, endpoint=_CANARY),
        dc.replace(_BASE, marker=dc.replace(_BASE.marker, ca=_CANARY)),
        dc.replace(_BASE, marker=dc.replace(_BASE.marker, uid=_CANARY)),
        dc.replace(_BASE, backend=dc.replace(_BASE.backend, storage=_CANARY)),
        dc.replace(_BASE, backend=dc.replace(_BASE.backend, connection=_CANARY)),
    ],
)
def test_refuse_untrusted_encoder_input(record: b.Identity) -> None:
    """A typed object does not establish a valid observation."""
    with pytest.raises(codec.InvalidIdentityError):
        codec.encode(record)


def _changes() -> tuple[b.Observation, ...]:
    """Build consistent replacements, including both independent marker views.

    Returns
    -------
    tuple[b.Observation, ...]
        Matching decoys with exactly one identity change per case.
    """
    other = "0" * 64
    marker = _BASE.marker
    return (
        dc.replace(
            _SAMPLE, container=other, admin=dc.replace(_SAMPLE.admin, container=other)
        ),
        dc.replace(_SAMPLE, backend=dc.replace(_SAMPLE.backend, storage=other)),
        dc.replace(
            _SAMPLE, image_id=other, image=dc.replace(_SAMPLE.image, image_id=other)
        ),
        dc.replace(
            _SAMPLE, image=dc.replace(_SAMPLE.image, manifest="sha256:" + other)
        ),
        dc.replace(
            _SAMPLE,
            port=42,
            client=dc.replace(_SAMPLE.client, endpoint="https://127.0.0.1:42"),
        ),
        dc.replace(_both_views(dc.replace(marker, ca=other)), node_ca=other),
        _both_views(dc.replace(marker, uid="00000000-0000-4000-8000-000000000001")),
    )


@pytest.mark.parametrize("changed", _changes())
def test_differential(changed: b.Observation) -> None:
    """Consistent replacements survive the wire and differ from the original."""
    recorded = codec.decode(codec.encode(_BASE))
    origin = dc.replace(
        _ORIGIN, backend=changed.backend, created_container=changed.container
    )
    alternate = b.confirm_agreement(recorded.request, origin, changed, changed)
    decoy = codec.decode(codec.encode(alternate))
    assert decoy == alternate != recorded, "Masked a changed binding"
    assert decoy.request == recorded.request, "Changed the frozen inputs"
    with pytest.raises(b.TargetMismatchError):
        b.confirm_agreement(recorded.request, _ORIGIN, _SAMPLE, changed)


def test_unencodable_owner() -> None:
    """An integer too large for the whole record must never enter the wire."""
    backend = dc.replace(_BASE.backend, uid=10**16384)
    with pytest.raises(codec.InvalidIdentityError):
        codec.encode(dc.replace(_BASE, backend=backend))
