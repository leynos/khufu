"""Exercise the failed preview through a real diagnostic worker."""

import secrets

import pytest
from pytest_bdd import given, scenario, then, when

from khufu.adapters import diagnostics as adapter
from khufu.application.diagnostics import Event
from khufu.application.publication import publish_diagnostic


@pytest.mark.usefixtures("capfd")
@scenario("features/diagnostics.feature", "A failed preview retains its exit status")
def test_preview_failure() -> None:
    """Observe a preview failure on the real worker."""


@given("a preview observation with a credential", target_fixture="observation")
def preview_observation() -> Event:
    """Prepare a fresh Secret observation.

    Returns
    -------
    Event
    """
    return Event("preview failed", {"data": {"credential": secrets.token_hex(24)}})


@when(
    "the failure is reported and the diagnostic stream is closed",
    target_fixture="status",
)
def report_failure(observation: Event) -> int:
    """Flush before inspecting the diagnostic.

    Returns
    -------
    int
    """
    diagnostics = adapter.Diagnostics()
    status, accepted = publish_diagnostic(7, observation, diagnostics)
    assert diagnostics.close(), "Flush failed"
    assert accepted, "Message rejected"
    return status


@then("the safe observation reaches stderr without changing the outcome")
def verify_failure(status: int, capfd: pytest.CaptureFixture[str]) -> None:
    """Require the actual empty field map rather than a silent handler."""
    assert status == 7, "Wrong status"
    out, err = capfd.readouterr()
    assert not out, "Unexpected stdout"
    if not err.strip().endswith('{"message":"preview failed","fields":{}}'):
        pytest.fail("Missing safe observation")
