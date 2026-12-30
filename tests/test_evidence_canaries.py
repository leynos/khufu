"""Prove each required evidence stream can falsify the no-leak claim."""

import base64
import io
import secrets
import urllib.parse as urls

import pytest

from khufu.application.diagnostics import Event, serialize
from tests.diagnostic_reports import private_report, variants
from tests.evidence_canaries import scan

_SURFACES = ("stdout", "stderr", "plan", "ledger", "logs", "bundle")


def _captures() -> dict[str, list[io.BytesIO]]:
    """Construct independent finite captures.

    Returns
    -------
    dict
        For example, an empty but explicitly captured stderr.
    """
    return {
        name: [io.BytesIO(b"" if name == "stderr" else b"ok")] for name in _SURFACES
    }


@pytest.mark.parametrize("surface", _SURFACES)
@private_report("Split exposure was not reported safely")
def test_splits(surface: str) -> None:
    """Every spelling must be detected even when no read contains it."""
    marker = "a +/@:" + secrets.token_hex(18)
    forms = {s.encode() for s in variants(marker)}
    assert {
        marker.encode(),
        urls.quote_from_bytes(marker.encode(), safe="").encode(),
        base64.standard_b64encode(marker.encode()),
    } <= forms, "Missing a required spelling"
    for pattern in forms:
        for cut in range(1, len(pattern)):
            captures = _captures()
            captures[surface].append(io.BytesIO(b"\xff" * (4096 - cut) + pattern))
            assert scan(marker, captures) == surface, "Wrong surface"


@pytest.mark.parametrize("surface", _SURFACES)
@private_report("Incomplete coverage accepted")
def test_missing(surface: str) -> None:
    """Omission, no streams and an empty stream are distinct failures."""
    marker = secrets.token_hex(18)
    for streams in (None, [], [io.BytesIO()]):
        if surface == "stderr" and streams:
            continue
        captures = _captures()
        if streams is None:
            del captures[surface]
        else:
            captures[surface] = streams
        with pytest.raises(ValueError, match="capture"):
            scan(marker, captures)


@pytest.mark.parametrize("binding", ["DATABASE_URL", "GHILLIE_DATABASE_URL"])
@private_report("Diagnostic evidence was unsafe")
def test_serialized(binding: str) -> None:
    """Only the diagnostic channel is real in this controlled exercise."""
    marker = "a +/@:" + secrets.token_hex(18)
    rendered = serialize(Event("probe", {binding: marker, "step": "deploy"}), (marker,))
    assert "deploy" in rendered, "Dropped the whole event"
    for content, expected in ((rendered, None), (marker, "logs")):
        captures = _captures()
        captures["logs"] = [io.BytesIO(content.encode())]
        assert scan(marker, captures) == expected, "Failed bypass control"
