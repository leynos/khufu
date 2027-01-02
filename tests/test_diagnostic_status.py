"""Check that setup, worker and publication failures are visible to callers."""

import types
from unittest import mock

import pytest

from khufu.adapters import diagnostics as adapter
from khufu.application.diagnostics import Event
from khufu.application.publication import Publication, publish_diagnostic


def _use_stream(patch: pytest.MonkeyPatch, behaviour: dict[str, object]) -> mock.Mock:
    """Replace only the stderr stream of a real logger.

    Returns
    -------
    mock.Mock
        The stream that the adapter will own.
    """
    stream = mock.Mock()
    stream.configure_mock(**behaviour)
    factory = types.SimpleNamespace(stderr=lambda: stream)
    patch.setattr(adapter.femto, "FemtoStreamHandler", factory)
    return stream


@pytest.mark.parametrize("component", ["FemtoLogger", "FemtoStreamHandler"])
def test_setup_failure_is_visible(
    monkeypatch: pytest.MonkeyPatch, component: str
) -> None:
    """The owner can detect a failed setup before emitting anything."""
    monkeypatch.setattr(adapter.femto, component, None)
    diagnostics = adapter.Diagnostics()
    assert not diagnostics.available, "Setup failure hidden"
    assert not diagnostics.emit("ignored"), "Unavailable sink accepted input"


@pytest.mark.timeout(8)
def test_worker_failure_is_visible(monkeypatch: pytest.MonkeyPatch) -> None:
    """An observed write failure makes an open sink unavailable."""
    stream = _use_stream(monkeypatch, {"handle.side_effect": KeyError})
    diagnostics = adapter.Diagnostics()
    assert diagnostics.available, "Healthy sink unavailable"
    assert diagnostics.emit("first"), "First message rejected"
    assert diagnostics._logger is not None, "Missing logger"
    diagnostics._logger.flush_handlers()
    stream.handle.assert_called_once()
    assert not diagnostics.available, "Worker failure hidden"
    assert not diagnostics.emit("second"), "Failed sink accepted input"
    assert not diagnostics.close(), "Worker failure forgotten"


def test_closed_sink_is_unavailable(monkeypatch: pytest.MonkeyPatch) -> None:
    """A clean close ends availability without reporting a failure."""
    _use_stream(monkeypatch, {"flush.return_value": True})
    diagnostics = adapter.Diagnostics()
    assert diagnostics.close(), "Clean close failed"
    assert not diagnostics.available, "Closed sink available"


@pytest.mark.parametrize("step", ["flush_handlers", "clear_handlers"])
def test_interrupted_close(monkeypatch: pytest.MonkeyPatch, step: str) -> None:
    """An interrupt reaches the caller after the stream is closed."""
    stream = _use_stream(monkeypatch, {"flush.return_value": True})
    logger = mock.Mock()
    logger.configure_mock(**{f"{step}.side_effect": KeyboardInterrupt})
    monkeypatch.setattr(adapter.femto, "FemtoLogger", lambda _name: logger)
    diagnostics = adapter.Diagnostics()
    with pytest.raises(KeyboardInterrupt):
        diagnostics.close()
    logger.clear_handlers.assert_called_once()
    stream.close.assert_called_once()
    assert not diagnostics.close(), "Interrupted close reported success"
    stream.close.assert_called_once()


@pytest.mark.parametrize(
    ("fields", "credentials"),
    [({"unknown": object()}, ()), ({}, ("message",))],
    ids=["unsupported-value", "unsafe-record"],
)
def test_invalid_event(fields: dict[str, object], credentials: tuple[str, ...]) -> None:
    """An event that cannot be made safe never reaches the sink."""
    sink = mock.Mock()
    result = publish_diagnostic(7, Event("x", fields), sink, credentials=credentials)
    assert result == (7, Publication.INVALID_EVENT), "Wrong status"
    sink.emit.assert_not_called()


@pytest.mark.parametrize(
    ("behaviour", "status"),
    [
        ({"return_value": True}, Publication.ACCEPTED),
        ({"return_value": False}, Publication.REJECTED),
        ({"side_effect": OSError}, Publication.REJECTED),
    ],
    ids=["accepted", "declined", "raised"],
)
def test_sink_status(behaviour: dict[str, object], status: Publication) -> None:
    """Report the sink's decision without replacing the original outcome."""
    sink = mock.Mock()
    sink.emit.configure_mock(**behaviour)
    outcome = object()
    original, actual = publish_diagnostic(outcome, Event("probe", {}), sink)
    assert original is outcome, "Outcome replaced"
    assert actual is status, "Wrong status"
    sink.emit.assert_called_once_with('{"message":"probe","fields":{}}')
