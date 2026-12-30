"""Drive the terminal observer with real committed job data."""

import pathlib
import sys
import typing as typ

import espresso
from pytest_bdd import given, scenario, then, when

from khufu import console
from khufu.domain.ledger import LedgerError
from khufu.tui.inspector import Inspector
from tests.submission_fixture import pending_job, snapshot

if typ.TYPE_CHECKING:
    import pytest


@scenario("features/inspector.feature", "Detach")
def test_detach() -> None:
    """Closing a window preserves the entire durable job."""


@given("a durable job", target_fixture="before")
def persisted(tmp_path: pathlib.Path) -> tuple[str, ...]:
    """Record the ledger before the observer starts.

    Returns
    -------
    tuple[str, ...]
        Complete logical contents.
    """
    pending_job(tmp_path / "khufu")
    return snapshot(tmp_path / "khufu")


@when("the inspector detaches")
def detach(tmp_path: pathlib.Path) -> None:
    """Actually run both the read command and quit command."""
    observer = Inspector(lambda: console.observations(tmp_path / "khufu"))
    observer.update(observer.refresh())
    assert "queued" in observer.view(), "Missing queued job"
    _, command = observer.update(espresso.KeyMsg("q"))
    assert command is espresso.quit_app, "Wrong detach action"
    assert isinstance(espresso.quit_app(), espresso.QuitMsg), "No quit message"


@then("the job is unchanged")
def unchanged(tmp_path: pathlib.Path, before: tuple[str, ...]) -> None:
    """Include cancellation requests and attempts in the comparison."""
    assert snapshot(tmp_path / "khufu") == before, "Observer changed durable state"


@scenario("features/inspector.feature", "Observation failure")
def test_unavailable() -> None:
    """An unavailable ledger cannot leak its exception text."""


def broken() -> tuple[str, ...]:
    """Simulate a storage failure.

    Raises
    ------
    LedgerError
        A diagnostic that should never reach the display.
    """
    message = "private canary"
    raise LedgerError(message)


@given("the job query fails", target_fixture="inspector")
def unavailable() -> Inspector:
    """Supply a broken reader.

    Returns
    -------
    Inspector
        An observer with a previously valid screen.
    """
    return Inspector(broken, ("stale",))


@when("the inspector refreshes")
def refresh(inspector: Inspector) -> None:
    """Deliver the command result to the model."""
    inspector.update(inspector.refresh())


@then("a bounded diagnostic replaces the run list")
def diagnostic(inspector: Inspector) -> None:
    """Replace stale content and avoid exposing exceptions."""
    screen = inspector.view()
    assert "unavailable" in screen, "Missing refusal"
    assert "private" not in screen, "Leaked diagnostic"
    assert "stale" not in screen, "Stale job shown"


def test_lazy_import(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Refuse machine input before the terminal module is resolved."""
    monkeypatch.setitem(sys.modules, "khufu.tui.inspector", None)
    monkeypatch.setattr(sys, "argv", ["khufu", "tui", "--json"])
    assert console.main() != 0, "Machine request accepted"
    assert "TERMINAL_REQUIRED" in capsys.readouterr().err, "Unexpected error code"


def test_viewport() -> None:
    """Scroll to a previously hidden attempt without triggering a query."""
    observer = Inspector(broken, tuple(f"step {n}" for n in range(20)))
    assert "step 16" not in observer.view(), "Viewport overflow"
    observer.update(espresso.KeyMsg("j"))
    assert "step 16" in observer.view(), "Scroll did not advance"
    observer.update(espresso.KeyMsg("k"))
    assert "step 0" in observer.view(), "Scroll did not return"
    assert observer.init() == observer.refresh, "Missing initial query"
    assert observer.key("r") == observer.refresh, "Missing refresh"


def test_empty(tmp_path: pathlib.Path) -> None:
    """Observation must never bootstrap a missing database."""
    target = pathlib.Path(tmp_path, "khufu")
    observer = Inspector(lambda: console.observations(target))
    observer.update(observer.refresh())
    assert "No jobs." in observer.view(), "Missing empty state"
    assert not target.exists(), "Created storage"
