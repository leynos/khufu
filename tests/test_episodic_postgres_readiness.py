"""Bind controlled extraction refusals without claiming live application success."""

import dataclasses as dc
from unittest import mock

from pytest_bdd import given, scenario, then, when

from tests.episodic_postgres import Extraction
from tests.test_episodic_postgres_fixture import OWNED, READY


@given(
    "a test database with passing connectivity and no migration",
    target_fixture="started",
)
@given("the recorded database has a replacement StatefulSet", target_fixture="started")
def _start() -> Extraction:
    """Register a simulated receipt before testing a boundary.

    Returns
    -------
    Extraction
        The isolated test lifecycle.
    """
    fixture = Extraction()
    fixture.start(OWNED)
    return fixture


@when("the extraction checks run", target_fixture="attempt")
def _exercise(started: Extraction) -> mock.Mock:
    """Supply connectivity without a migration.

    Returns
    -------
    mock.Mock
        A recorder for any attempted consumer operation.
    """
    operation = mock.Mock()
    started.exercise(OWNED, dc.replace(READY, head=""), operation)
    return operation


@then("the missing migration prevents the operation")
def _blocked(started: Extraction, attempt: mock.Mock) -> None:
    """Check the independent migration result."""
    attempt.assert_not_called()
    assert started.primary == "migration", "Connectivity accepted alone"


@when("the extraction cleanup runs", target_fixture="removal")
def _close(started: Extraction) -> mock.Mock:
    """Present a different StatefulSet UID during cleanup.

    Returns
    -------
    mock.Mock
        The monitored removal boundary.
    """
    remove = mock.Mock()
    started.close(dc.replace(OWNED, workload_uid="replacement"), remove)
    return remove


@then("the replacement remains untouched and cleanup is refused")
def _preserved(started: Extraction, removal: mock.Mock) -> None:
    """Require the independent cleanup refusal."""
    assert not removal.called, "Issued a foreign deletion"
    assert started.cleanup == "refused", "Lost refusal"


@scenario(
    "features/episodic_postgres_extraction.feature",
    "Database connectivity cannot establish migration success",
)
def test_migration() -> None:
    """Reject readiness without migration evidence."""


@scenario(
    "features/episodic_postgres_extraction.feature",
    "Preserve a similarly named foreign database",
)
def test_cleanup() -> None:
    """Refuse removal on ownership drift."""
