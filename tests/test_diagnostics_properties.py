"""Generate adversarial diagnostic names, encodings and worker histories."""

import json
import secrets
import urllib.parse as urls
from unittest import mock

import pytest
from hypothesis import given
from hypothesis import strategies as st

from khufu.adapters import diagnostics as adapter
from khufu.application import diagnostics as policy
from tests.diagnostic_reports import private_report

# Independent contract inventory so dropping a suffix also fails the test.
_SUFFIXES = [
    "token",
    "password",
    "credential",
    "credentials",
    "secret",
    "authorization",
    "clientcertificate",
    "clientcertificatedata",
    "clientkey",
    "clientkeydata",
    "certificateauthoritydata",
    "apikey",
    "accesskey",
    "privatekey",
    "privatekeydata",
    "passwordhash",
    "passphrase",
    "sessionkey",
    "secretkey",
    "secretkeydata",
    "databaseurl",
    "valkeyurl",
]


@pytest.mark.parametrize("suffix", _SUFFIXES)
@given(
    prefix=st.text(max_size=20),
    separator=st.sampled_from(["_", "-", ".", " ", ""]),
    casing=st.integers(min_value=0, max_value=2**24 - 1),
)
def test_sensitive_suffix(
    suffix: str, prefix: str, separator: str, casing: int
) -> None:
    """Every suffix omits both direct fields and named bindings."""
    key = prefix + separator.join(
        char.upper() if casing & (1 << index) else char
        for index, char in enumerate(suffix)
    )
    binding = {"name": key, "value": "omit"}
    event = policy.Event("safe", {key: "omit", "bindings": [binding], "step": "kept"})
    assert json.loads(policy.serialize(event))["fields"] == {
        "bindings": [{}],
        "step": "kept",
    }, "Unexpected field retention"


@given(
    left=st.text(),
    right=st.text(),
    size=st.integers(min_value=8, max_value=16),
    escape=st.sampled_from(["%2B", "%2b", "+"]),
)
@private_report("Unsafe mixed escape report")
def test_mixed_escapes(left: str, right: str, size: int, escape: str) -> None:
    """Quoted credentials are removed even in keys with arbitrary neighbours."""
    assert _safe_report(left, right, size, escape), "Unsafe mixed escape report"


def _safe_report(left: str, right: str, size: int, escape: str) -> bool:
    """Check mixed escapes without exposing values, e.g. on a leaking key.

    Returns
    -------
    bool
        Whether safe content survives and every canary disappears.
    """
    # Hypothesis reports arguments on failure. Keep the canary out of them
    # and keep pytest --showlocals from rendering the diagnostic record.
    tail = secrets.token_hex(size)
    secret = "marker/:+" + tail
    quoted = left + "marker%2f%3A" + escape + tail + right
    event = policy.Event(quoted, {"safe": "present", quoted: quoted})
    record = json.loads(policy.serialize(event, (secret,)))
    fields = record["fields"]
    texts = (record["message"], *fields, *fields.values())
    return fields.get("safe") == "present" and all(
        secret not in urls.unquote(text) and tail not in text for text in texts
    )


@given(actions=st.lists(st.sampled_from(["emit", "drop", "close"]), max_size=24))
def test_worker_history(actions: list[str]) -> None:
    """Only accepted writes reach the logger and the first close drains once."""
    delivered: list[str] = []
    logger = mock.Mock()
    logger.configure_mock(info=delivered.append)
    stream = mock.Mock(failed=False)
    with (
        mock.patch.object(adapter.femto, "FemtoLogger", return_value=logger),
        mock.patch.object(adapter, "_Stream", return_value=stream),
    ):
        worker = adapter.Diagnostics()
        closed = False
        healthy = True
        attempted: list[str] = []
        for action in [*actions, "emit", "close", "close", "emit"]:
            if action == "close":
                assert worker.close() is healthy, "Close lost sticky state"
                closed = True
                continue
            logger.configure_mock(**{"get_dropped.return_value": int(action == "drop")})
            if healthy and not closed:
                attempted.append(action)
                healthy = action != "drop"
            assert worker.emit(action) is (healthy and not closed), (
                "Emission state diverged"
            )
            assert delivered == attempted, "Unexpected delivery history"
        logger.flush_handlers.assert_called_once()
        logger.clear_handlers.assert_called_once()
        stream.handler.close.assert_called_once()


@private_report("Lost safe context")
def test_preserve_escaped_context() -> None:
    """Keep the safe prefix and suffix when only escape casing differs."""
    secret = "marker/:" + secrets.token_hex(12)
    text = "before " + urls.quote(secret, safe="").replace("%2F", "%2f") + " after"
    record = json.loads(policy.serialize(policy.Event(text, {text: text}), (secret,)))
    expected = "before [redacted] after"
    if record != {"message": expected, "fields": {expected: expected}}:
        pytest.fail("Lost safe context around an encoded value", pytrace=False)
