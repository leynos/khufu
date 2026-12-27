"""Generate one independent target disagreement in either observation."""

import copy
from unittest import mock

import pytest
from hypothesis import given
from hypothesis import strategies as st

from khufu.application.target import Live, Recorded, dispatch
from khufu.domain import bootstrap as b
from khufu.domain.environment import Creation
from khufu.schemas.envelope import Exit, Failure
from tests.test_target_verification import _LIVE, _RECORDED

_PATHS = (
    "environment_id",
    "fingerprint",
    "kubeconfig",
    "node.backend.uid",
    "node.backend.storage",
    "node.backend.connection",
    "node.backend.local_rootless",
    "node.container",
    "node.image_id",
    "node.image.image_id",
    "node.image.manifest",
    "node.image.repositories",
    "node.port",
    "node.node_ca",
    "node.client.context",
    "node.client.endpoint",
    "node.client.marker.ca",
    "node.client.marker.uid",
    "node.admin.container",
    "node.admin.marker.ca",
    "node.admin.marker.uid",
)


_RECORDED_PATHS = (
    "kubeconfig",
    "identity.request.environment_id",
    "identity.backend.uid",
    "identity.backend.storage",
    "identity.backend.connection",
    "identity.backend.local_rootless",
    "identity.container",
    "identity.image_id",
    "identity.manifest",
    "identity.marker.ca",
    "identity.marker.uid",
    "identity.endpoint",
)


type _Evidence = (
    Recorded
    | b.Identity
    | Creation
    | Live
    | b.Observation
    | b.Backend
    | b.Image
    | b.Client
    | b.Administrator
    | b.Marker
)


def _change[T: _Evidence](item: T, path: str, suffix: str) -> T:
    """Copy one nested dataclass field and leave all sibling fields unchanged.

    Returns
    -------
    T
        An observation with exactly one changed leaf.
    """
    name, _, rest = path.partition(".")
    original = getattr(item, name)
    if rest:
        value = _change(original, rest, suffix)
    else:
        match original:
            case bool():
                value = False
            case int():
                value = original + 1
            case tuple():
                value = ()
            case _:
                value = original + suffix
    return copy.replace(item, **{name: value})


@pytest.mark.parametrize("path", _PATHS)
@given(st.text(min_size=1, max_size=14))
def test_disagreement(path: str, suffix: str) -> None:
    """No mutation reaches the controlled boundary after a single change."""
    changed: Live = _change(_LIVE, path, suffix)
    assert changed != _LIVE, "Control did not change target"
    for samples in ([changed], [_LIVE, changed]):
        _require_refusal(_RECORDED, samples)


@pytest.mark.parametrize("path", _RECORDED_PATHS)
@given(
    st.text(alphabet="abcdefghijklmnopqrstuvwxyz0123456789", min_size=1, max_size=14)
)
def test_changed_record(path: str, suffix: str) -> None:
    """A changed readiness record must fail against unchanged live evidence."""
    changed = _change(_RECORDED, path, suffix)
    assert changed != _RECORDED, "Record did not change"
    _require_refusal(changed, [_LIVE])


def _require_refusal(recorded: Recorded, samples: list[Live]) -> None:
    """Require a classified stop at the first discrepancy and unchanged history."""
    observe = mock.Mock(side_effect=samples)
    port = _CommandPort()
    result = dispatch(recorded, observe, port.issue)
    assert not port.commands, "Unexpected dispatch"
    assert port.ledger == ["created"], "Unexpected ledger entry"
    assert port.inventory == {_RECORDED.kubeconfig: 1}, "Changed inventory"
    assert isinstance(result, Failure), "Target mismatch ignored"
    assert result.exit == 6, "Wrong exit"
    assert observe.call_count == len(samples), "Wrong sample order"


class _CommandPort:
    """Record every attempt and model its ledger and inventory effects."""

    def __init__(self) -> None:
        """Seed pre-existing readiness history."""
        self.commands: list[Recorded] = []
        self.ledger = ["created"]
        self.inventory = {_RECORDED.kubeconfig: 1}

    def issue(self, record: Recorded) -> None:
        """Apply one controlled command to the selected target."""
        self.commands.append(record)
        self.ledger.append("applied")
        self.inventory[record.kubeconfig] += 1


def test_admitted_command() -> None:
    """Ensure the same port really changes both histories on admission."""
    port = _CommandPort()
    observe = mock.Mock(side_effect=[_LIVE, _LIVE])
    result = dispatch(_RECORDED, observe, port.issue)
    assert result is None, "Matching target refused"
    assert port.commands == [_RECORDED], "Wrong target or command count"
    assert port.ledger == ["created", "applied"], "Lost ledger change"
    assert port.inventory == {_RECORDED.kubeconfig: 2}, "Lost inventory change"


def test_observation_failure() -> None:
    """Preserve the adapter failure and stop before the effect callback."""
    error = Failure(Exit.EXECUTION_FAILURE, "SELECTION_FAILED", "Unavailable.")
    port = _CommandPort()
    observe = mock.Mock(side_effect=[_LIVE, error])
    assert dispatch(_RECORDED, observe, port.issue) is error, "Failure replaced"
    assert not port.commands, "Command issued after observation failed"
