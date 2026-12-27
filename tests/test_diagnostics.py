"""Verify redaction before delivery and independence from diagnostic failures."""

import base64
import json
import secrets
import types
import urllib.parse as urls
from unittest import mock

import pytest
from hypothesis import given as generate
from hypothesis import strategies as st

from khufu.adapters import diagnostics as adapter
from khufu.application.diagnostics import Event, serialize
from khufu.application.publication import publish_diagnostic


def _variants(secret: str) -> tuple[str, ...]:
    """Build the attack spellings independently of the serializer.

    Returns
    -------
    tuple[str, ...]
        Plain, quoted, mixed-case and base64 spellings.
    """
    return (
        urls.quote(secret, safe="").replace("%2F", "%2f"),
        urls.quote_plus(secret).replace("%2B", "%2b"),
        secret,
        urls.quote(secret, safe=""),
        urls.quote_plus(secret),
        base64.b64encode(secret.encode()).decode("ascii"),
    )


def _check_safe(text: str, secret: str) -> None:
    """Fail without including the diagnostic or canary in pytest output."""
    if any(item in text for item in _variants(secret)):
        pytest.fail("Credential reached diagnostic output", pytrace=False)


@pytest.mark.parametrize(
    "binding",
    [
        "DATABASE_URL",
        "GHILLIE_DATABASE_URL",
        "VALKEY_URL",
        "AWS_SECRET_ACCESS_KEY",
        "private-key",
        "accessKey",
        "client_secret",
        "passwordHash",
    ],
)
def test_binding(binding: str) -> None:
    """Deployment bindings cannot expose a connection string."""
    secret = secrets.token_hex(18)
    event = Event("ready", {binding: secret, "step": "deploy"})
    rendered = serialize(event)
    _check_safe(rendered, secret)
    assert json.loads(rendered)["fields"] == {"step": "deploy"}, "Unexpected fields"


@generate(st.binary(min_size=16, max_size=48))
def test_nested_redaction(suffix: bytes) -> None:
    """Encoded variants and sensitive subtrees cannot survive serialization."""
    secret = "a +/@:" + suffix.hex()
    nested = {
        "client-key-data": "drop",
        "token": "drop",
        "stringData": {"a": "drop"},
        "data": ["drop"],
        "step": "safe",
    }
    forms = [
        secret,
        urls.quote(secret, safe=""),
        urls.quote_plus(secret),
        base64.b64encode(secret.encode()).decode("ascii"),
    ]
    original = nested.copy()
    event = Event(" ".join(forms), {"manifest": [nested], secret: forms})
    rendered = serialize(event, (secret,))
    _check_safe(rendered, secret)
    assert json.loads(rendered)["fields"]["manifest"] == [{"step": "safe"}], (
        "Unsafe field"
    )
    assert nested == original, "Input mutated"


def test_unknown_url_credentials() -> None:
    """URL omission does not depend on registering the credential first."""
    secret = secrets.token_hex(24)
    result = serialize(
        Event(
            f"source https://host/?key={secret}",
            {"target": f"postgresql+asyncpg://user:{secret}@host/db"},
        )
    )
    _check_safe(result, secret)
    assert "source" in result, "The entire event was discarded"


def _worker_credentials() -> tuple[str, str]:
    """Generate an independent canary and all its spellings.

    Returns
    -------
    tuple[str, str]
        The credential and the message payload.
    """
    secret = "X+/ " + secrets.token_hex(24)
    return secret, " ".join(_variants(secret))


def _safe_output(capfd: pytest.CaptureFixture[str], secret: str) -> tuple[str, str]:
    """Check both streams before inspecting other assertions.

    Returns
    -------
    tuple[str, str]
        Sanitized stdout and stderr.
    """
    out, err = capfd.readouterr()
    _check_safe(out, secret)
    _check_safe(err, secret)
    return out, err


@pytest.mark.timeout(8)
def test_independent_workers(capfd: pytest.CaptureFixture[str]) -> None:
    """Each real worker flushes its own records, including after a peer closes."""
    first = adapter.Diagnostics()
    second = adapter.Diagnostics()
    secret, forms = _worker_credentials()
    _, accepted = publish_diagnostic(
        1, Event("first " + forms, {forms: forms}), first, credentials=(secret,)
    )
    assert accepted, "First message rejected"
    assert first.close(), "First worker did not drain"
    assert first.close(), "Close changed its result"
    assert not first.emit("late"), "Closed worker accepted another event"
    assert second.emit("second"), "Peer was closed"
    assert second.close(), "Peer did not drain"
    out, err = _safe_output(capfd, secret)
    assert not out, "Unexpected stdout"
    assert "first" in err, "Missing first message"
    assert "second" in err, "Missing second message"
    assert "late" not in err, "Message accepted after close"


class BrokenStream:
    """Witness receipt before injecting a worker-side failure."""

    def __init__(self) -> None:
        """Track messages and cleanup independently."""
        self.received: list[str] = []
        self.closed = False

    def handle(self, _logger: str, _level: str, message: str) -> None:
        """Record the exact value reaching the first handler.

        Raises
        ------
        KeyError
            Simulated stream failure.
        """
        self.received.append(message)
        raise KeyError

    def flush(self) -> bool:
        """Return success despite the earlier failure.

        Returns
        -------
        bool
        """
        return True

    def close(self) -> None:
        """Record attempted cleanup."""
        self.closed = True


@pytest.mark.timeout(8)
@pytest.mark.parametrize("outcome", [0, 1])
def test_failure_independence(
    monkeypatch: pytest.MonkeyPatch, outcome: int, capfd: pytest.CaptureFixture[str]
) -> None:
    """A real asynchronous callback failure must preserve either exit status."""
    stream = BrokenStream()
    monkeypatch.setattr(
        adapter.femto,
        "FemtoStreamHandler",
        types.SimpleNamespace(stderr=lambda: stream),
    )
    diagnostics = adapter.Diagnostics()
    secret, forms = _worker_credentials()
    result = publish_diagnostic(
        outcome,
        Event("marker " + forms, {forms: forms}),
        diagnostics,
        credentials=(secret,),
    )
    healthy = diagnostics.close()
    out, err = _safe_output(capfd, secret)
    assert not out, "Callback wrote to stdout"
    assert not err, "Callback wrote to stderr"
    assert not healthy, "Handler failure ignored"
    assert stream.closed, "Failed handler not closed"
    assert len(stream.received) == 1, "Never reached the handler"
    _check_safe(stream.received[0], secret)
    assert "marker" in stream.received[0], "Wrong handler input"
    assert result == (outcome, True), "Logging replaced the command outcome"


def _fail(*_args: object) -> None:
    """Simulate a failed stream or logger operation.

    Raises
    ------
    KeyError
        Simulated stream failure.
    """
    raise KeyError


@pytest.mark.parametrize("stage", ["create", "dispatch", "flush", "rejected", "close"])
def test_worker_failures(monkeypatch: pytest.MonkeyPatch, stage: str) -> None:
    """Flush failure must not prevent cleanup or manufacture success."""
    stream = BrokenStream()
    factory = _fail if stage == "create" else lambda: stream
    monkeypatch.setattr(
        adapter.femto, "FemtoStreamHandler", types.SimpleNamespace(stderr=factory)
    )
    if stage == "close":
        monkeypatch.setattr(stream, "close", _fail)
    if stage == "flush":
        monkeypatch.setattr(stream, "flush", _fail)
    if stage == "rejected":
        monkeypatch.setattr(stream, "flush", lambda: False)
    if stage == "dispatch":
        logger = mock.Mock(wraps=adapter.femto.FemtoLogger("probe"))
        logger.configure_mock(**{"info.side_effect": KeyError})
        monkeypatch.setattr(adapter.femto, "FemtoLogger", lambda _name: logger)
    diagnostics = adapter.Diagnostics()
    if stage == "dispatch":
        assert not diagnostics.emit("ignored"), "Failed dispatch accepted"
        logger.info.assert_called_once_with("ignored")
    assert not diagnostics.close(), "Failure was ignored"
    assert not diagnostics.close(), "Repeated close cleared the failure"
    assert not diagnostics.emit("late"), "Closed sink accepted input"
    if stage in {"flush", "rejected"}:
        assert stream.closed, "Failed flush skipped cleanup"


@pytest.mark.parametrize("invalid", [object(), {1: "bad"}])
def test_invalid_fields_never_reach_handler(
    invalid: object, capfd: pytest.CaptureFixture[str]
) -> None:
    """No repr fallback or partial message is allowed."""
    diagnostics = adapter.Diagnostics()
    result = publish_diagnostic(7, Event("unsafe", {"unknown": invalid}), diagnostics)
    assert diagnostics.close(), "Failed to flush empty worker"
    assert result == (7, False), "Invalid event changed outcome"
    out, err = capfd.readouterr()
    assert not out, "Invalid event reached stdout"
    assert not err, "Invalid event reached stderr"


@pytest.mark.parametrize("error", [KeyError, OSError, RuntimeError])
def test_unavailable_port(error: type[Exception]) -> None:
    """Preserve the application outcome when the port itself raises."""
    sink = mock.Mock()
    sink.configure_mock(**{"emit.side_effect": error})
    assert publish_diagnostic(7, Event("failed", {}), sink) == (7, False), (
        "Port replaced failure"
    )
    sink.emit.assert_called_once()


@pytest.mark.parametrize("raises", [True, False])
def test_logger_drain(monkeypatch: pytest.MonkeyPatch, *, raises: bool) -> None:
    """Both logger flush failure modes still detach and close the stream."""
    logger = mock.Mock(wraps=adapter.femto.FemtoLogger("probe"))
    logger.configure_mock(**{"flush_handlers.return_value": False})
    if raises:
        logger.configure_mock(**{"flush_handlers.side_effect": LookupError})
    stream = BrokenStream()
    monkeypatch.setattr(adapter.femto, "FemtoLogger", lambda _name: logger)
    monkeypatch.setattr(
        adapter.femto,
        "FemtoStreamHandler",
        types.SimpleNamespace(stderr=lambda: stream),
    )
    assert not adapter.Diagnostics().close(), "Logger failure ignored"
    logger.clear_handlers.assert_called_once()
    assert stream.closed, "Handler was left open"


def test_callback_failure_is_sticky(monkeypatch: pytest.MonkeyPatch) -> None:
    """A later successful flush cannot erase a write failure."""
    stream = BrokenStream()
    monkeypatch.setattr(
        adapter.femto,
        "FemtoStreamHandler",
        types.SimpleNamespace(stderr=lambda: stream),
    )
    callback = adapter._Stream()
    callback.handle("khufu", "INFO", "first")
    assert stream.received == ["first"], "No callback"
    assert not callback.flush(), "Write failure forgotten"


def test_registered_spellings_in_keys() -> None:
    """Mask mixed percent escape casing before emitting structured keys."""
    secret, forms = _worker_credentials()
    rendered = serialize(Event(forms, {forms: "safe"}), (secret,))
    _check_safe(rendered, secret)
    assert "safe" in rendered, "Non-sensitive field was discarded"


def test_interruption_reaches_caller() -> None:
    """Control flow exceptions remain observable by the command owner."""
    sink = mock.Mock()
    sink.configure_mock(**{"emit.side_effect": KeyboardInterrupt})
    with pytest.raises(KeyboardInterrupt):
        publish_diagnostic(7, Event("interrupt", {}), sink)


def _verify_worker(
    event: Event,
    capfd: pytest.CaptureFixture[str],
    canaries: tuple[str, ...],
    credentials: tuple[str, ...] = (),
) -> None:
    """Observe the worker callback while forwarding to the actual stderr handler."""
    stream = adapter._Stream
    with mock.patch.object(
        stream, "handle", autospec=True, side_effect=stream.handle
    ) as spy:
        diagnostics = adapter.Diagnostics()
        result = publish_diagnostic(7, event, diagnostics, credentials=credentials)
        healthy = diagnostics.close()
    out, err = capfd.readouterr()
    assert spy.call_count == 1, "Expected exactly one worker callback"
    message = spy.call_args.args[-1]
    for secret in canaries:
        _check_safe(message, secret)
        _check_safe(out, secret)
        _check_safe(err, secret)
    assert healthy, "Diagnostic delivery failed"
    assert result == (7, True), "Diagnostic delivery changed the outcome"
    assert not out, "Unexpected stdout"
    assert json.loads(message)["fields"]["stage"] == "safe", "Lost safe field"
    assert message in err, "Missing worker output"


@pytest.mark.timeout(8)
def test_encoded_bindings_at_handler(capfd: pytest.CaptureFixture[str]) -> None:
    """Neither kubeconfig bindings nor partial escapes may reach a sink."""
    binding = secrets.token_hex(18)
    secret = "a/b" + secrets.token_hex(18)
    escaped = "%61%2Fb" + secret[3:]
    env = [{"name": "AWS_SECRET_ACCESS_KEY", "value": binding}]
    event = Event(escaped, {escaped: "key", "exec": {"env": env}, "stage": "safe"})
    _verify_worker(event, capfd, (binding, escaped, secret), (secret,))


@pytest.mark.timeout(8)
@pytest.mark.parametrize("name", ["SECRET_KEY", "django-secretKey", "secret.key.data"])
@pytest.mark.parametrize("named", [False, True])
def test_secret_key_at_handler(
    name: str, capfd: pytest.CaptureFixture[str], *, named: bool
) -> None:
    """Reject unregistered key material in direct and named fields."""
    canary = secrets.token_hex(18)
    fields = {"name": name, "value": canary} if named else {name: canary}
    event = Event("probe", {"nested": fields, "stage": "safe"})
    _verify_worker(event, capfd, (canary,))


@pytest.mark.parametrize("accepted", [False, True])
def test_publication_result(*, accepted: bool) -> None:
    """Expose the enqueue decision independently of application outcome."""
    sink = mock.Mock()
    sink.configure_mock(**{"emit.return_value": accepted})
    outcome = object()
    original, queued = publish_diagnostic(outcome, Event("probe", {}), sink)
    assert original is outcome, "Outcome replaced"
    assert queued is accepted, "Sink result lost"
    sink.emit.assert_called_once_with('{"message":"probe","fields":{}}')
