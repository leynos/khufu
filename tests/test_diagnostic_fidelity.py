"""Verify lossless masking through the real stderr diagnostic handler.

Publish through the application service and check the drained message against
an independent record, including field order and neighbouring escapes.
"""

import json
import secrets

import pytest

from khufu.adapters.diagnostics import Diagnostics
from khufu.application.diagnostics import Event, serialize
from khufu.application.publication import publish_diagnostic
from tests import diagnostic_reports as reports


def _check_delivery(
    capfd: pytest.CaptureFixture[str],
    event: Event,
    secret: str,
    expected: dict[str, object],
) -> None:
    """Require the exact intended JSON at the end of one worker record."""
    sink = Diagnostics()
    try:
        outcome = publish_diagnostic(7, event, sink, credentials=(secret,))
    finally:
        healthy = sink.close()
    out, err = capfd.readouterr()
    reports.check_safe(out, secret)
    reports.check_safe(err, secret)
    assert not out, "Unexpected stdout"
    assert healthy, "Diagnostic did not drain"
    assert outcome == (7, True), "Diagnostic was not accepted"
    assert len(err.splitlines()) == 1, "Expected one stderr record"
    record = json.dumps(expected, separators=(",", ":"))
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
    _check_delivery(capfd, event, secret, expected)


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
    _check_delivery(capfd, event, secret, {"message": "checked", "fields": expected})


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
