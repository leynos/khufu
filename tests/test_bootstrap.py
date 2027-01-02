"""Check public creation evidence against independent node-admin reads.

Exercise bootstrap.authenticate with competing local identities and namespace
observations. The checks protect the future readiness transaction against
stable decoys and replacements between observations.
"""

import dataclasses as dc

import pytest
from hypothesis import given
from hypothesis import strategies as st

from khufu.domain import bootstrap as b
from tests.test_environment_create import NODE, _request

_BACKEND = b.Backend(
    uid=1001, storage="a" * 64, connection="b" * 64, local_rootless=True
)
_ORIGIN = b.Origin(_BACKEND, absent=True, created_container="c" * 64)
_MARKER = "23d303b3-5a19-4b0e-a94f-b12fbf758aa5"
_PIN = "docker.io/kindest/node@" + NODE.partition("@")[2]
_IMAGE = b.Image("d" * 64, "sha256:" + "e" * 64, ("unrelated", _PIN))
_VIEW = b.Marker("f" * 64, _MARKER)
_SAMPLE = b.Observation(
    backend=_BACKEND,
    container="c" * 64,
    image_id="d" * 64,
    image=_IMAGE,
    port=41443,
    node_ca="f" * 64,
    client=b.Client("kind-preview", "https://127.0.0.1:41443", _VIEW),
    admin=b.Administrator("c" * 64, _VIEW),
)


def test_matching_views() -> None:
    """Confirm all durable fields and pin membership beyond the first digest."""
    request = _request()
    result = b.confirm_agreement(request, _ORIGIN, _SAMPLE, _SAMPLE)
    assert result.request == request, "Lost normalized creation request"
    assert result.backend == _BACKEND, "Lost engine identity"
    assert result.container == _ORIGIN.created_container, "Wrong container"
    assert result.marker == _VIEW, "Wrong namespace or CA"
    assert result.endpoint == _SAMPLE.client.endpoint, "Lost mapped endpoint"
    assert result.image_id == _IMAGE.image_id, "Confused config with manifest"
    assert result.manifest == _IMAGE.manifest, "Lost platform manifest"
    assert "unrelated" not in repr(result), "Reflected untrusted digest list"


@pytest.mark.parametrize(
    "origin",
    [
        dc.replace(_ORIGIN, absent=False),
        dc.replace(_ORIGIN, created_container="9" * 64),
        dc.replace(_ORIGIN, created_container="c" * 12),
    ],
)
def test_provenance(origin: b.Origin) -> None:
    """A name or an existing node never proves ownership."""
    with pytest.raises(b.TargetMismatchError):
        b.confirm_agreement(_request(), origin, _SAMPLE, _SAMPLE)


@pytest.mark.parametrize(
    "backend",
    [
        dc.replace(_BACKEND, uid=0),
        dc.replace(_BACKEND, uid=True),
        dc.replace(_BACKEND, storage="canary"),
        dc.replace(_BACKEND, connection=""),
        dc.replace(_BACKEND, local_rootless=False),
    ],
)
def test_foreign_engine(backend: b.Backend) -> None:
    """Even matching readings cannot authorize a rootful or unbound engine."""
    observed = dc.replace(_SAMPLE, backend=backend)
    with pytest.raises(b.TargetMismatchError) as caught:
        b.confirm_agreement(
            _request(), dc.replace(_ORIGIN, backend=backend), observed, observed
        )
    assert "canary" not in str(caught.value), "Raw engine value leaked"


@pytest.mark.parametrize(
    "sample",
    [
        dc.replace(_SAMPLE, backend=dc.replace(_BACKEND, uid=1010)),
        dc.replace(_SAMPLE, backend=dc.replace(_BACKEND, connection="d" * 64)),
        dc.replace(_SAMPLE, backend=dc.replace(_BACKEND, storage="c" * 64)),
        dc.replace(_SAMPLE, container="a" * 64),
        dc.replace(_SAMPLE, image_id="a" * 64),
        dc.replace(_SAMPLE, image=dc.replace(_IMAGE, manifest="d" * 64)),
        dc.replace(
            _SAMPLE,
            image=dc.replace(
                _IMAGE, repositories=(_PIN.replace("docker.io", "foreign"),)
            ),
        ),
        dc.replace(_SAMPLE, node_ca="d" * 64),
        dc.replace(_SAMPLE, port=0),
        dc.replace(_SAMPLE, client=dc.replace(_SAMPLE.client, context="kind-decoy")),
        dc.replace(
            _SAMPLE,
            client=dc.replace(
                _SAMPLE.client, endpoint="https://127.0.0.1:41443@foreign"
            ),
        ),
        dc.replace(
            _SAMPLE,
            client=dc.replace(_SAMPLE.client, marker=b.Marker("e" * 64, _MARKER)),
        ),
        dc.replace(_SAMPLE, admin=b.Administrator("a" * 64, _VIEW)),
        dc.replace(
            _SAMPLE, admin=b.Administrator("c" * 64, b.Marker("e" * 64, _MARKER))
        ),
        dc.replace(
            _SAMPLE,
            admin=b.Administrator(
                "c" * 64, b.Marker("f" * 64, "00000000-0000-4000-8000-000000000001")
            ),
        ),
    ],
)
def test_invalid_observations(sample: b.Observation) -> None:
    """A stable decoy in both samples still fails the independent comparison."""
    with pytest.raises(b.TargetMismatchError):
        b.confirm_agreement(_request(), _ORIGIN, sample, sample)


@given(st.integers(min_value=1, max_value=65535).filter(lambda port: port != 41443))
def test_replacement(port: int) -> None:
    """A valid but replaced binding between observations invalidates readiness."""
    client = dc.replace(_SAMPLE.client, endpoint=f"https://127.0.0.1:{port}")
    changed = dc.replace(_SAMPLE, client=client, port=port)
    assert (
        b.confirm_agreement(_request(), _ORIGIN, changed, changed).endpoint
        == client.endpoint
    ), "Bad test fixture"
    with pytest.raises(b.TargetMismatchError):
        b.confirm_agreement(_request(), _ORIGIN, _SAMPLE, changed)


def _both_views(marker: b.Marker) -> b.Observation:
    """Replace the two independent namespace observations together.

    Returns
    -------
    b.Observation
        A candidate whose client and node-admin views agree.
    """
    return dc.replace(
        _SAMPLE,
        client=dc.replace(_SAMPLE.client, marker=marker),
        admin=dc.replace(_SAMPLE.admin, marker=marker),
    )


def test_changed_marker() -> None:
    """Both observations are internally consistent but the namespace was replaced."""
    marker = b.Marker("f" * 64, "23d303b3-5a19-4b0e-a94f-b12fbf758aa6")
    changed = _both_views(marker)
    assert (
        b.confirm_agreement(_request(), _ORIGIN, changed, changed).marker == marker
    ), "Bad fixture"
    with pytest.raises(b.TargetMismatchError):
        b.confirm_agreement(_request(), _ORIGIN, _SAMPLE, changed)


def test_empty_uid() -> None:
    """Agreement on a missing UID cannot authenticate the marker."""
    marker = b.Marker("f" * 64, "")
    missing = _both_views(marker)
    with pytest.raises(b.TargetMismatchError):
        b.confirm_agreement(_request(), _ORIGIN, missing, missing)
