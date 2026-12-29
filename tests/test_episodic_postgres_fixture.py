"""Exercise the temporary database harness without cluster credentials."""

import dataclasses as dc
from unittest import mock

import pytest

from tests.episodic_postgres import Checks, Extraction, Ownership, State

OWNED = Ownership("cluster", "ns-uid", "run-1", "svc-uid", "pod-set-uid", "secret-uid")
READY = Checks(
    service=True,
    pg_ready=True,
    binding_name="episodic-local",
    key="database-url",
    head="20261123_000019",
    http_status=200,
    probes=(("database", "ok"),),
    writable=True,
)


@pytest.mark.parametrize(
    ("checks", "reason"),
    [
        (dc.replace(READY, service=False), "service"),
        (dc.replace(READY, pg_ready=False), "postgres"),
        (dc.replace(READY, binding_name="other"), "binding"),
        (dc.replace(READY, key="other"), "binding"),
        (dc.replace(READY, head=""), "migration"),
        (dc.replace(READY, head="20261010_000013"), "migration"),
        (dc.replace(READY, http_status=503), "database"),
        (dc.replace(READY, probes=()), "database"),
        (dc.replace(READY, probes=(("database", "failed"),)), "database"),
        (dc.replace(READY, probes=(*READY.probes, ("other", "failed"))), "readiness"),
        (dc.replace(READY, writable=False), "storage"),
    ],
)
def test_block_operation(checks: Checks, reason: str) -> None:
    """A missing prerequisite must fail before any application operation."""
    fixture = Extraction()
    fixture.start(OWNED)
    operation = mock.Mock()
    fixture.exercise(OWNED, checks, operation)
    operation.assert_not_called()
    assert fixture.state is State.FAILED, "False readiness"
    fixture.close(OWNED, lambda _: True)
    assert fixture.primary == reason, "Teardown masked the primary refusal"
    assert fixture.cleanup == "removed", "Cleanup not confirmed"


@pytest.mark.parametrize("field", [field.name for field in dc.fields(Ownership)])
def test_wrong_owner(field: str) -> None:
    """Refuse the same named objects under any changed identity."""
    fixture = Extraction()
    fixture.start(OWNED)
    foreign = dc.replace(OWNED, **{field: "different"})
    effect = mock.Mock()
    fixture.exercise(foreign, READY, effect)
    fixture.close(foreign, effect)
    effect.assert_not_called()
    assert fixture.primary == "ownership", "Foreign operation admitted"
    assert fixture.cleanup == "refused", "Foreign deletion admitted"


def test_recheck_after_interrupt() -> None:
    """Only a matching retry can finish an interrupted cleanup."""
    fixture = Extraction()
    assert fixture.state is State.ABSENT, "Unexpected initial ownership"
    fixture.start(OWNED)
    assert fixture.state is State.STARTING, "Skipped startup"
    operation = mock.Mock()
    fixture.exercise(OWNED, READY, operation)
    operation.assert_called_once_with()
    assert fixture.state is State.READY, "Valid operation blocked"
    remove = mock.Mock(side_effect=[InterruptedError, False, True])
    with pytest.raises(InterruptedError):
        fixture.close(OWNED, remove)
    assert fixture.cleanup == "pending", "Lost interruption"
    fixture.close(dc.replace(OWNED, namespace_uid="replaced"), remove)
    remove.assert_called_once_with(OWNED)
    fixture.close(OWNED, remove)
    assert fixture.cleanup == "pending", "Unconfirmed deletion"
    fixture.close(OWNED, remove)
    fixture.close(OWNED, remove)
    assert fixture.state is State.CLEANED, "Missing teardown receipt"
    assert remove.call_args_list == [mock.call(OWNED)] * 3, "Wrong deletion attempts"
    assert fixture.primary == "passed", "Lost operation result"


def test_application_failure() -> None:
    """Report a failed application operation independently of successful cleanup."""
    fixture = Extraction()
    fixture.start(OWNED)
    with pytest.raises(RuntimeError):
        fixture.exercise(OWNED, READY, mock.Mock(side_effect=RuntimeError))
    assert fixture.state is State.FAILED, "Failed operation marked ready"
    fixture.close(OWNED, lambda _: True)
    assert (fixture.primary, fixture.cleanup) == ("operation", "removed"), (
        "Lost outcome"
    )


def test_cancel_before_or_during_startup() -> None:
    """Cancellation before a receipt cannot authorize a deletion."""
    fixture = Extraction()
    remove = mock.Mock(return_value=True)
    with pytest.raises(ValueError, match="Incomplete"):
        fixture.start(dc.replace(OWNED, service_uid=""))
    with pytest.raises(ValueError, match="Incomplete"):
        fixture.start(dc.replace(OWNED, service_uid=OWNED.namespace_uid))
    fixture.close(OWNED, remove)
    remove.assert_not_called()
    with pytest.raises(ValueError, match="Incomplete"):
        fixture.start(OWNED)
    fixture = Extraction()
    fixture.start(OWNED)
    fixture.close(OWNED, remove)
    remove.assert_called_once_with(OWNED)
    with pytest.raises(ValueError, match="No pending"):
        fixture.exercise(OWNED, READY, mock.Mock())
