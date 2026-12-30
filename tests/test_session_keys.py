"""Exercise the worker receipt protocol and one-shot input independently."""

import base64
import dataclasses as dc
import json
import os
from unittest import mock

import pytest
from pytest_bdd import given, scenario, then, when

from khufu.adapters.session_keys import session_input
from khufu.application.session_keys import ensure_session
from khufu.domain.session_keys import Pending, Receipt, Scope, Seen

TARGET = Scope("cluster-a", "preview", "web-session")
CREATED = Receipt(TARGET, "uid-a", "17")
LIVE = Seen(CREATED, has_key=True)


@dc.dataclass(slots=True)
class Worker:
    """Record the create count independently of the visible object."""

    record: Pending | Receipt | None = None
    live: Seen | None = None
    result: Seen | None = LIVE
    events: list[str] = dc.field(default_factory=list)

    def _record[T](self, scope: Scope, operation: str, response: T) -> T:
        """Reject misdirected operations before recording their position.

        Returns
        -------
        T
            The configured reply, for example a prior receipt.
        """
        assert scope == TARGET, "Wrong operation target"
        self.events.append(operation)
        return response

    def inventory(self, scope: Scope) -> Pending | Receipt | None:
        """Read prior intent.

        Returns
        -------
        Pending | Receipt | None
            For example, an interrupted create leaves pending intent.
        """
        return self._record(scope, "inventory", self.record)

    def observe(self, scope: Scope) -> Seen | None:
        """Read the exact object.

        Returns
        -------
        Seen | None
            For example, a competing object remains visible after a race.
        """
        return self._record(scope, "read", self.live)

    def create(self, scope: Scope) -> Receipt:
        """Record one attempt.

        Returns
        -------
        Receipt
            For example, the UID returned by the create response.
        """
        self.record = self._record(scope, "create", CREATED)
        self.live = self.result
        return CREATED


@scenario("features/session_keys.feature", "An existing session survives redeployment")
def test_existing() -> None:
    """Reuse without creating any replacement."""


@given("a recorded session Secret with its expected key", target_fixture="worker")
def existing_secret() -> Worker:
    """Arrange a prior deployment.

    Returns
    -------
    Worker
        Matching inventory and cluster.
    """
    return Worker(CREATED, LIVE)


@when("the worker requests the session Secret again", target_fixture="receipt")
def redeploy(worker: Worker) -> Receipt:
    """Run the same operation as cold creation.

    Returns
    -------
    Receipt
        Identity selected for reuse.
    """
    return ensure_session(TARGET, worker)


@then("the original UID is returned without creating a key")
def verify_reuse(worker: Worker, receipt: Receipt) -> None:
    """Ensure the write boundary was never crossed."""
    assert receipt == CREATED, "Changed identity"
    assert worker.events.count("create") == 0, "Rotated key"
    assert worker.events[-1] == "read", "Lost fresh observation"


def test_cold() -> None:
    """The create response alone cannot attest the mounted key."""
    worker = Worker()
    assert ensure_session(TARGET, worker) == CREATED, "Missing receipt"
    assert worker.events == ["inventory", "read", "create", "read"], "Missing check"


@pytest.mark.parametrize(
    "observation",
    [
        None,
        Seen(CREATED, has_key=False),
        Seen(dc.replace(CREATED, uid="uid-b"), has_key=True),
        Seen(dc.replace(CREATED, version="18"), has_key=True),
        Seen(
            dc.replace(CREATED, scope=dc.replace(TARGET, cluster="other")), has_key=True
        ),
        Seen(
            dc.replace(CREATED, scope=dc.replace(TARGET, namespace="other")),
            has_key=True,
        ),
    ],
)
@pytest.mark.parametrize("cold", [True, False])
def test_drift(observation: Seen | None, *, cold: bool) -> None:
    """Refuse mismatches both after creation and on a later invocation."""
    worker = Worker(result=observation) if cold else Worker(CREATED, observation)
    with pytest.raises(ValueError, match="reconciliation"):
        ensure_session(TARGET, worker)
    assert worker.events.count("create") == int(cold), "Recreated a key"


@pytest.mark.parametrize("live", [None, LIVE])
def test_pending(live: Seen | None) -> None:
    """An interrupted operation cannot be replayed automatically."""
    worker = Worker(Pending.CREATE, live)
    with pytest.raises(ValueError, match="reconciliation"):
        ensure_session(TARGET, worker)
    assert "create" not in worker.events, "Repeated an interrupted create"


def test_competing_creation() -> None:
    """A conflict followed by a live foreign object cannot grant ownership."""
    worker = Worker()
    with mock.patch.object(Worker, "create", side_effect=FileExistsError) as create:
        with pytest.raises(FileExistsError):
            ensure_session(TARGET, worker)
        create.assert_called_once_with(TARGET)
    worker.live = LIVE
    with pytest.raises(ValueError, match="reconciliation"):
        ensure_session(TARGET, worker)
    assert "create" not in worker.events, "Replaced a foreign key"


def test_input(capfd: pytest.CaptureFixture[str]) -> None:
    """Use public test bytes to verify the exact binary mount and pipe lifetime."""
    sample = bytes(range(64))
    with (
        mock.patch("secrets.token_bytes", return_value=sample) as draw,
        session_input(TARGET) as reader,
    ):
        assert not os.get_inheritable(reader.fileno()), "Inherited descriptor"
        document = json.load(reader)
        assert not reader.read(), "Replayed input"
    draw.assert_called_once_with(64)
    assert reader.closed, "Open descriptor"
    encoded = document.pop("data")
    assert set(encoded) == {"session_key"}, "Unexpected key"
    assert base64.b64decode(encoded["session_key"], validate=True) == sample, "Mount"
    metadata = document.pop("metadata")
    assert metadata == {"name": TARGET.name, "namespace": TARGET.namespace}, (
        "Unexpected target or annotations"
    )
    assert document == {"apiVersion": "v1", "kind": "Secret", "type": "Opaque"}, (
        "Unexpected resource type or extra fields"
    )
    assert capfd.readouterr() == ("", ""), "Unexpected diagnostic"


@pytest.mark.parametrize("name", ["", "-preview", "x" * 64, "bad/value"])
def test_invalid_scope(name: str) -> None:
    """Reject labels that cannot be used in the bounded create document."""
    with pytest.raises(ValueError, match="scope"):
        dc.replace(TARGET, name=name)


@pytest.mark.parametrize("field", ["uid", "version"])
def test_missing_identity(field: str) -> None:
    """A missing identifier cannot be used as evidence of ownership."""
    with pytest.raises(ValueError, match="identity"):
        dc.replace(CREATED, **{field: " "})


def test_foreign_inventory() -> None:
    """Two consistent but misdirected reads still fail the caller's scope."""
    foreign = dc.replace(CREATED, scope=dc.replace(TARGET, cluster="foreign"))
    worker = Worker(foreign, Seen(foreign, has_key=True))
    with pytest.raises(ValueError, match="reconciliation"):
        ensure_session(TARGET, worker)
    assert "create" not in worker.events, "Replaced a foreign key"


def test_interrupted_input() -> None:
    """An interrupted dispatch must release even an unread pipe."""
    largest = dc.replace(TARGET, name="a" * 63, namespace="b" * 63)
    dispatch = mock.Mock(side_effect=InterruptedError)
    with pytest.raises(InterruptedError), session_input(largest) as reader:
        dispatch(reader)
    dispatch.assert_called_once_with(reader)
    assert reader.closed, "Interrupted dispatch retained an open reader"
