"""Exercise the failed preview through a real diagnostic worker."""

import secrets

import pytest
from pytest_bdd import given, scenario, then, when

from khufu.adapters import diagnostics as adapter
from khufu.application.diagnostics import Event
from khufu.application.publication import Publication, publish_diagnostic
from tests.diagnostic_reports import check_safe, private_report


@pytest.mark.usefixtures("capfd")
@scenario("features/diagnostics.feature", "A failed preview retains its exit status")
def test_preview_failure() -> None:
    """Observe a preview failure on the real worker."""


@given("a preview observation with a credential", target_fixture="observation")
def preview_observation() -> tuple[Event, str]:
    """Prepare a fresh Secret observation.

    Returns
    -------
    tuple[Event, str]
        The event and the credential to check on both streams.
    """
    secret = secrets.token_hex(24)
    return Event("preview failed", {"data": {"credential": secret}}), secret


@when(
    "the failure is reported and the diagnostic stream is closed",
    target_fixture="result",
)
@private_report("Worker observation failed")
def report_failure(
    observation: tuple[Event, str], capfd: pytest.CaptureFixture[str]
) -> tuple[int, bool, bool, bool, bool]:
    """Flush before inspecting the diagnostic.

    Returns
    -------
    tuple[int, bool, bool, bool, bool]
        Status, acceptance, drain, stdout silence and safe stderr.
    """
    diagnostics = adapter.Diagnostics()
    event, secret = observation
    status, published = publish_diagnostic(7, event, diagnostics)
    drained = diagnostics.close()
    out, err = capfd.readouterr()
    check_safe(out, secret)
    check_safe(err, secret)
    expected = '{"message":"preview failed","fields":{}}'
    safe = err.strip().endswith(expected) and len(err.splitlines()) == 1
    return status, published is Publication.ACCEPTED, drained, not out, safe


@then("the safe observation reaches stderr without changing the outcome")
def verify_failure(result: tuple[int, bool, bool, bool, bool]) -> None:
    """Require the actual empty field map rather than a silent handler."""
    status, accepted, drained, silent, safe = result
    assert status == 7, "Wrong status"
    assert accepted, "Message rejected"
    assert drained, "Flush failed"
    assert silent, "Unexpected stdout"
    assert safe, "Missing safe observation"
