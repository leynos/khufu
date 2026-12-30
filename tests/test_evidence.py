"""Verify collection boundaries with application records and generated canaries."""

import base64
import dataclasses as dc
import json
import secrets
import urllib.parse as urls

import hypothesis as hyp
import hypothesis.strategies as st
import pytest
from pytest_bdd import given, scenarios, then, when

from khufu.application.evidence import Capture, Channel, Source, collect, preserve
from khufu.domain.ledger import Digest
from khufu.schemas.bounds import select_page
from khufu.schemas.envelope import Success
from tests.test_plan_digest import witness

scenarios("features/evidence.feature")
_REQUEST = "req_" + "0" * 16


@dc.dataclass(frozen=True, slots=True, repr=False)
class Probe:
    """A local manifest and a value that must never appear in the response."""

    source: Source
    credential: str
    document: bytes


@given("a Secret manifest with a generated credential", target_fixture="probe")
def secret_manifest() -> Probe:
    """Use the nested Ghillie binding.

    Returns
    -------
    Probe
        The actual Secret name with synthetic content.
    """
    name = witness("ghillie").bindings[0].secret
    value = secrets.token_hex(16)
    document = {
        "metadata": {"name": name, "annotations": {"raw": value}},
        "kind": "Secret",
        "data": {"payload": value},
        "stringData": {"note": value},
    }
    source = Source(Channel.MANIFEST, name)
    return Probe(source, value, json.dumps(document).encode())


@when("evidence is collected", target_fixture="capture")
def capture_manifest(probe: Probe) -> Capture:
    """Collect without relying on the canary being in the known inventory.

    Returns
    -------
    Capture
        Sanitized metadata.
    """
    return collect((probe.source,), lambda _: probe.document, ())


@then("the public resource name survives without payload fields")
def verify_manifest(probe: Probe, capture: Capture) -> None:
    """Keep enough evidence to distinguish complete removal from redaction."""
    assert capture.complete, "Safe projection refused"
    assert probe.source.name.encode() in capture.encoded, "Lost identity"
    assert probe.credential.encode() not in capture.encoded, "Leaked data"
    assert b"annotations" not in capture.encoded, "Leaked annotations"


@pytest.mark.parametrize("app", ["episodic", "ghillie"])
def test_streams(app: str) -> None:
    """Page current and previous logs independently of sensitive inputs."""
    source = Source(Channel.CURRENT, witness(app).application)
    previous = Source(Channel.PREVIOUS, app)
    credential = secrets.token_hex(10) + "/+"
    escaped = urls.quote(credential, safe="")
    encoded = base64.b64encode(credential.encode()).decode()
    text = f"safe {credential} {escaped} {encoded}\nhttps://unit.invalid/token"
    records = {source: text.encode(), previous: b"earlier"}
    capture = collect(tuple(records), records.__getitem__, (credential,))
    assert capture.complete, "Unexpected partial capture"
    for item in (credential, escaped, encoded, "unit.invalid"):
        assert item.encode() not in capture.encoded, "Unsafe log"
    page = capture.logs()
    reply = select_page(page, "logs.get", {"limit": 1}, _REQUEST)
    assert isinstance(reply, Success), "Log page unavailable"
    assert reply.next_cursor, "Missing continuation"
    assert "safe" in str(reply.result), "Lost continuation"
    assert "earlier" in str(page.records), "Lost previous logs"


@pytest.mark.parametrize(
    ("channel", "kind", "status"),
    [
        (Channel.POD, "Pod", {"phase": "Running"}),
        (Channel.EVENT, "Event", {}),
        (Channel.JOB, "Job", {"succeeded": 1}),
    ],
)
def test_resource(channel: Channel, kind: str, status: dict[str, object]) -> None:
    """Keep only closed resource observations under the selected identity."""
    selection = Source(channel, "episodic")
    doc = {"kind": kind, "metadata": {"name": "episodic"}, "status": status}
    doc.update({"type": "Normal", "reason": "Started"})
    capture = collect((selection,), lambda _: json.dumps(doc).encode(), ())
    assert capture.complete, "Incomplete status"
    assert kind.encode() in capture.encoded, "Missing status"
    doc["metadata"] = {"name": "other"}
    rejected = collect((selection,), lambda _: json.dumps(doc).encode(), ())
    assert not rejected.complete, "Wrong identity accepted"


@pytest.mark.parametrize("value", [b"{", b"[]", b"\xff", b"x" * 65537, None])
def test_bad_input(value: bytes | None) -> None:
    """Keep malformed, unavailable and oversized records distinct from success."""
    sample = secret_manifest()
    capture = collect((sample.source,), lambda _: value, ())
    assert not capture.complete, "Bad source accepted"
    assert b"unavailable" in capture.encoded, "Unexplained capture failure"


def test_failed_transport() -> None:
    """Keep a primary failure without disclosing the transport diagnostic."""
    source = Source(Channel.CURRENT, "ghillie")

    def fail(_source: Source) -> bytes:
        """Simulate an unavailable authenticated worker observation.

        Raises
        ------
        OSError
            Always.
        """
        message = "private failure detail"
        raise OSError(message)

    capture = collect((source,), fail, ())
    assert not capture.complete, "Missing source accepted"
    assert b"private" not in capture.encoded, "Leaked transport detail"


@hyp.given(st.integers(min_value=0, max_value=4096))
def test_line_boundary(length: int) -> None:
    """Never expose part of a known value at the log line boundary."""
    source = Source(Channel.CURRENT, "ghillie")
    secret = "SENS" + secrets.token_hex(12)
    data = ("x" * length + secret).encode()
    capture = collect((source,), lambda _: data, (secret,))
    assert b"SENS" not in capture.encoded, "Partial canary"
    assert len(capture.encoded) <= 65536, "Exceeded capture budget"


@pytest.mark.parametrize("size", [0, 100, 101, 65000])
def test_log_limits(size: int) -> None:
    """Keep record truncation visible even without another page."""
    source = Source(Channel.CURRENT, "ghillie")
    capture = collect((source,), lambda _: b"x\n" * size, ())
    assert len(capture.logs().records) == min(size, 100) * int(size <= 32768), "Bad cap"
    assert capture.complete == (size <= 100), "Incorrect truncation status"


@pytest.mark.parametrize("invalid", [(), (Source(Channel.CURRENT, "../unsafe"),)])
def test_bad_selection(invalid: tuple[Source, ...]) -> None:
    """Reject missing and untrusted selections before collection."""
    with pytest.raises(ValueError, match="selection"):
        collect(invalid, lambda _: b"", ())


def test_bundle_limit() -> None:
    """Charge JSON escaping against the aggregate byte budget."""
    sources = tuple(Source(Channel.CURRENT, f"pod-{i}") for i in range(65))
    capture = collect(sources, lambda _: b'"' * 1024, ())
    assert not capture.complete, "Oversized collection passed"
    assert len(capture.encoded) <= 65536, "Exceeded aggregate limit"
    assert 0 < len(capture.logs().records) < 64, "Ignored escaped bytes"


def test_capture_order() -> None:
    """Require acknowledged storage before handing evidence to cleanup."""
    sequence: list[str] = []

    def store(data: bytes) -> Digest:
        """Acknowledge the stored, redacted representation.

        Returns
        -------
        Digest
            Content identity.
        """
        sequence.append("store")
        return Digest.of(data)

    def read(source: Source) -> bytes:
        """Record worker acquisition order.

        Returns
        -------
        bytes
            Harmless observation.
        """
        sequence.append(source.channel.value)
        return b"safe"

    items = (Source(Channel.CURRENT, "api"), Source(Channel.PREVIOUS, "api"))
    capture = collect(items, read, ())
    assert preserve(capture, store) == Digest.of(capture.encoded), "Wrong receipt"
    assert sequence == ["current", "previous", "store"], "Observation order changed"
    assert preserve(capture, lambda _: Digest.of(b"other")) is None, "Stale receipt"
    missing = collect(items, lambda _: None, ())
    assert preserve(missing, store) is None, "Missing sources released cleanup"
    assert sequence.count("store") == 2, "Dropped partial evidence"


@pytest.mark.parametrize(
    ("channel", "body"),
    [
        (Channel.POD, {"kind": "Job"}),
        (Channel.POD, {"kind": "Pod", "status": {"phase": {"private": 1}}}),
        (Channel.EVENT, {"kind": "Event", "type": "x:y", "reason": "Start"}),
        (Channel.JOB, {"kind": "Job", "status": {"failed": -1}}),
    ],
)
def test_invalid_status(channel: Channel, body: dict[str, object]) -> None:
    """Refuse a mismatched kind and nested or malformed public fields."""
    source = Source(channel, "api")
    data = json.dumps({**body, "metadata": {"name": source.name}}).encode()
    capture = collect((source,), lambda _: data, ())
    assert not capture.complete, "Invalid source passed"
    assert b"private" not in capture.encoded, "Unexpected raw field"


def test_complete_identity() -> None:
    """Persist the difference between complete and partial retained prefixes."""
    sources = tuple(Source(Channel.CURRENT, f"pod-{i}") for i in range(65))
    full = collect(sources[:-1], lambda _: b"ok", ())
    partial = collect(sources, lambda _: b"ok", ())
    assert full.entries == partial.entries, "Unexpected record difference"
    assert full.complete, "Boundary rejected"
    assert not partial.complete, "Selection overflow accepted"
    assert full.logs().revision != partial.logs().revision, "Stale cursor could replay"
