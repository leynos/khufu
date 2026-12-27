"""Generate one independent target disagreement in either observation."""

import copy
from unittest import mock

import pytest
from hypothesis import given
from hypothesis import strategies as st

from khufu.application.target import Live, guard
from khufu.domain import bootstrap as b
from khufu.schemas.envelope import Failure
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


type _Evidence = (
    Live | b.Observation | b.Backend | b.Image | b.Client | b.Administrator | b.Marker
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
        observe = mock.Mock(side_effect=samples)
        effect = mock.Mock()
        result = guard(_RECORDED, observe)
        if result is None:
            effect()
        effect.assert_not_called()
        assert isinstance(result, Failure), "Target mismatch ignored"
        assert result.exit == 6, "Wrong exit"
        assert observe.call_count == len(samples), "Wrong sample order"
