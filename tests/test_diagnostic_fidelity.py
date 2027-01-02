"""Verify lossless masking through the real stderr diagnostic handler.

Publish through the application service and check the drained message against
an independent record, including field order and neighbouring escapes.
"""

import json
import secrets
from unittest import mock

import pytest

from khufu.adapters import diagnostics as adapter
from khufu.application.diagnostics import Event, serialize
from khufu.application.publication import Publication, publish_diagnostic
from tests import diagnostic_reports as reports


def _publish(
    event: Event, sink: adapter.Diagnostics, credentials: tuple[str, ...]
) -> bool:
    """Drain the real worker and verify the primary outcome independently.

    Returns
    -------
    bool
        Whether publication accepted the diagnostic.
    """
    primary = object()
    try:
        outcome, status = publish_diagnostic(
            primary, event, sink, credentials=credentials
        )
    finally:
        healthy = sink.close()
    assert healthy, "Diagnostic did not drain"
    assert outcome is primary, "Primary outcome changed"
    return status is Publication.ACCEPTED


def _check_delivery(
    capfd: pytest.CaptureFixture[str],
    event: Event,
    credentials: tuple[str, ...],
    expected: dict[str, object],
) -> None:
    """Require the exact intended JSON at the end of one worker record."""
    sink = adapter.Diagnostics()
    with mock.patch.object(
        adapter._Stream, "handle", autospec=True, side_effect=adapter._Stream.handle
    ) as handler:
        accepted = _publish(event, sink, credentials)
    out, err = capfd.readouterr()
    for secret in credentials:
        reports.check_safe(out, secret)
        reports.check_safe(err, secret)
    assert not out, "Unexpected stdout"
    assert accepted is True, "Diagnostic was not accepted"
    assert len(err.splitlines()) == 1, "Expected one stderr record"
    record = json.dumps(expected, separators=(",", ":"))
    assert handler.call_count == 1, "Expected one callback"
    assert handler.call_args.args[-1] == record, "Unexpected handler input"
    assert err.rstrip().endswith(record), "Unexpected handler record"


@reports.private_report("Changed safe escapes around a registered spelling")
def test_escape_fidelity(capfd: pytest.CaptureFixture[str]) -> None:
    """Preserve unrelated escapes around repeated mixed-case matches."""
    secret = "Mark/:" + secrets.token_hex(18)
    encoded = reports.variants(secret)[0]
    text = f"π%2f{encoded}%ab {encoded}%3e"
    safe = "π%2f[redacted]%ab [redacted]%3e"
    event = Event(text, {text: [text, "mark/:"]})
    expected: dict[str, object] = {"message": safe, "fields": {safe: [safe, "mark/:"]}}
    _check_delivery(capfd, event, (secret,), expected)


@pytest.mark.parametrize("order", ["forward", "reverse"])
@reports.private_report("Lost or displaced a field after key redaction")
def test_key_fidelity(order: str, capfd: pytest.CaptureFixture[str]) -> None:
    """Reserve literal keys even when they follow colliding nested spellings."""
    secret = "Mark/:" + secrets.token_hex(18)
    encoded = reports.variants(secret)[0]
    pairs = [(secret, 1), (encoded, 2)]
    if order == "reverse":
        pairs.reverse()
    masked = "[redacted]"
    literal = {masked: 3, f"{masked}#2": 4}
    nested: dict[str, object] = dict(pairs)
    nested.update(literal)
    nested[f"{encoded}#3"] = 7
    nested["password"] = object()
    event = Event("checked", {"nested": nested, secret: 5, encoded: 6})
    expected = {
        "nested": {
            f"{masked}#4": pairs[0][1],
            f"{masked}#5": pairs[1][1],
            **literal,
            f"{masked}#3": 7,
        },
        masked: 5,
        f"{masked}#2": 6,
    }
    _check_delivery(capfd, event, (secret,), {"message": "checked", "fields": expected})


def test_scalar_types() -> None:
    """Preserve distinct JSON types even where Python compares them equal."""
    fields: dict[str, object] = {"count": 3, "ratio": 0.5, "ok": True, "missing": None}
    actual = json.loads(serialize(Event("checked", fields)))["fields"]
    assert type(actual["count"]) is int, "Integer changed type"
    assert type(actual["ratio"]) is float, "Ratio changed type"
    assert actual["ok"] is True, "Boolean changed type"
    assert actual["missing"] is None, "Null changed type"
    assert actual == fields, "Scalar values changed"


@pytest.mark.parametrize("value", [float("nan"), float("inf"), float("-inf")])
def test_nonfinite(value: float) -> None:
    """Reject numbers that have no standard JSON representation."""
    with pytest.raises(ValueError, match="Out of range float"):
        serialize(Event("checked", {"ratio": value}))


def test_safe_binding() -> None:
    """Retain the name and value of a non-sensitive binding."""
    binding = {"name": "step", "value": "safe"}
    actual = json.loads(serialize(Event("checked", {"binding": binding})))
    assert actual["fields"]["binding"] == binding, "Lost public binding"


@reports.private_report("A route collision reproduced a registered suffix")
def test_route_suffix(capfd: pytest.CaptureFixture[str]) -> None:
    """The alias suffix itself must not reproduce the sole credential."""
    event = Event("checked", {"route#2": 1, "route%232": 2})
    expected = {"route[redacted]": 1, "route[redacted]#3": 2}
    _check_delivery(capfd, event, ("#2",), {"message": "checked", "fields": expected})


@pytest.mark.parametrize(
    ("tail", "blocked"),
    [
        ("", "#2"),
        ("edge", "edge#2"),
        ("edge%2f", "edge%2F#2"),
        ("edge%2f", "f#2"),
        ("edge%2b", "edge+#2"),
        ("edge%2f+", "edge/+#2"),
        ("edge+", "edge #2"),
        ("edge%20+", "edge  #2"),
    ],
)
@reports.private_report("Generated alias contained a registered spelling")
def test_alias_guard(
    tail: str, blocked: str, capfd: pytest.CaptureFixture[str]
) -> None:
    """Check the complete candidate and keep the following literal alias."""
    secret = "Mark/:" + secrets.token_hex(18)
    encoded = reports.variants(secret)[0]
    name = "[redacted]" + tail
    event = Event("checked", {secret + tail: 1, encoded + tail: 2, name + "#3": 3})
    expected = {name: 1, name + "#4": 2, name + "#3": 3}
    _check_delivery(
        capfd, event, (secret, blocked), {"message": "checked", "fields": expected}
    )


@reports.private_report("Reserved names consumed the unsafe alias budget")
def test_last_safe_alias(capfd: pytest.CaptureFixture[str]) -> None:
    """Skip 64 reservations and 63 unsafe names before the final attempt."""
    secret = "Mark/:" + secrets.token_hex(18)
    encoded = reports.variants(secret)[0]
    reserved = {f"[redacted]#{i}": i for i in range(2, 66)}
    blocked = tuple(f"]#{i}" for i in range(66, 129))
    event = Event("checked", {secret: 1, encoded: 2, **reserved})
    expected = {"[redacted]": 1, "[redacted]#129": 2, **reserved}
    _check_delivery(
        capfd, event, (secret, *blocked), {"message": "checked", "fields": expected}
    )


@pytest.mark.parametrize("limit", ["prefix", "exact"])
@reports.private_report("Unsafe alias exhaustion escaped the publication boundary")
def test_alias_exhaustion(limit: str, capfd: pytest.CaptureFixture[str]) -> None:
    """Stop before handler dispatch and preserve the primary outcome."""
    secret = "Mark/:" + secrets.token_hex(18)
    blocked = ("#",) if limit == "prefix" else tuple(f"]#{i}" for i in range(66, 130))
    credentials = (secret, *blocked)
    event = Event("checked", {secret: 1, reports.variants(secret)[0]: 2})
    if limit == "exact":
        # Start at 66 so the next candidate, 130, has no blocked prefix.
        event.fields.update({f"[redacted]#{i}": i for i in range(2, 66)})
    _check_rejection(capfd, event, credentials, r"^No safe diagnostic alias$")


def _check_rejection(
    capfd: pytest.CaptureFixture[str],
    event: Event,
    credentials: tuple[str, ...],
    reason: str,
) -> None:
    """Verify that serialization fails before the real stderr sink is called."""
    sink = adapter.Diagnostics()
    with mock.patch.object(sink, "emit", wraps=sink.emit) as emit:
        accepted = _publish(event, sink, credentials)
    out, err = capfd.readouterr()
    assert not out, "Unexpected stdout"
    assert not err, "Unexpected handler output"
    emit.assert_not_called()
    assert accepted is False, "Unsafe diagnostic accepted"
    with pytest.raises(ValueError, match=reason):
        serialize(event, credentials)


@pytest.mark.parametrize(
    ("credential", "text"),
    [
        ("[redacted]", "[redacted]"),
        ("redacted", "redacted"),
        ("acted", "before acted after"),
        ("pre[redacted]", "prepre[redacted]"),
        ("[redacted]post", "[redacted]postpost"),
        ("redacted", "https://example.invalid/path"),
        ("redacted", "%72edacted"),
    ],
)
@reports.private_report("A completed mask recreated a registered spelling")
def test_mask_overlap(
    credential: str, text: str, capfd: pytest.CaptureFixture[str]
) -> None:
    """Blank the unsafe string, including a key beside an existing empty key."""
    event = Event(text, {"nested": [{text: text, "": 2, "#2": 3}], "step": "safe"})
    expected = {"nested": [{"#3": "", "": 2, "#2": 3}], "step": "safe"}
    _check_delivery(capfd, event, (credential,), {"message": "", "fields": expected})


@pytest.mark.parametrize(
    ("credential", "value"),
    [
        ("message", "safe"),
        ("fields", "safe"),
        (r"\u03c0", "π"),
        (r"\n", "line\nbreak"),
        ("42", 42),
        ('left","right', ["left", "right"]),
        ('left%2F","right', ["left%2f", "right"]),
        ('left/+","right', ["left%2f+", "right"]),
        ('left/ ","right', ["left%2f+", "right"]),
    ],
)
@reports.private_report("The serialized JSON recreated a registered spelling")
def test_wire_rejection(
    credential: str, value: object, capfd: pytest.CaptureFixture[str]
) -> None:
    """JSON framing, escaping and non-string values must also be safe."""
    event = Event("checked", {"step": value})
    _check_rejection(capfd, event, (credential,), r"^Unsafe diagnostic record$")


@reports.private_report("The fixed marker was itself a registered spelling")
def test_mask_is_credential(capfd: pytest.CaptureFixture[str]) -> None:
    """A marker overlap in the message alone must preserve the record."""
    event = Event("redacted", {})
    _check_delivery(capfd, event, ("redacted",), {"message": "", "fields": {}})
