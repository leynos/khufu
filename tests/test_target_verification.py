"""Require two matching live observations before a controlled effect."""

import dataclasses as dc
import typing as typ
from unittest import mock

import pytest

from khufu.adapters.commands import ClusterTarget, namespace_query, release_status
from khufu.adapters.private_kubeconfig import publish, select
from khufu.application.target import Live, Recorded, dispatch, guard
from khufu.domain import bootstrap as b
from khufu.schemas.envelope import Exit, Failure
from tests.test_bootstrap import _ORIGIN, _SAMPLE, _both_views
from tests.test_client_document import document
from tests.test_environment_create import _request

if typ.TYPE_CHECKING:
    from pathlib import Path


_REQUEST = _request()
_RECORDED = Recorded(
    b.confirm_agreement(_REQUEST, _ORIGIN, _SAMPLE, _SAMPLE),
    "/private/preview/kubeconfig",
)
_LIVE = Live(
    _REQUEST.environment_id, _REQUEST.fingerprint, _RECORDED.kubeconfig, _SAMPLE
)


def test_current_target() -> None:
    """Every invocation rechecks the exact stored target twice."""
    observe = mock.Mock(return_value=_LIVE)
    for _ in range(2):
        assert guard(_RECORDED, observe) is None, "Current target refused"
    assert observe.call_count == 4, "Verification cached"


@pytest.mark.parametrize("at", [0, 1])
def test_missing(at: int) -> None:
    """Missing evidence stops the sequence on either read."""
    observe = mock.Mock(side_effect=[_LIVE] * at + [None])
    result = guard(_RECORDED, observe)
    assert isinstance(result, Failure), "Missing observation accepted"
    assert result.exit == 6, "Wrong refusal"
    assert observe.call_count == at + 1, "Extra observation"


def test_infrastructure() -> None:
    """Preserve the adapter's independent prerequisite classification."""
    missing = Failure(Exit.HOST_PREREQUISITE, "MISSING_TOOL", "Client unavailable.")
    assert guard(_RECORDED, lambda: missing) is missing, "Lost prerequisite"


@pytest.mark.parametrize(
    "path",
    [
        "",
        "/kubeconfig",
        "//x/kubeconfig",
        "/x\x00/kubeconfig",
        "ambient/kubeconfig",
        "/private/../kubeconfig",
        "/x//kubeconfig",
        "/x/config",
    ],
)
def test_invalid_record(path: str) -> None:
    """Agreement on invalid private paths is insufficient."""
    stored = dc.replace(_RECORDED, kubeconfig=path)
    current = dc.replace(_LIVE, kubeconfig=path)
    assert guard(stored, lambda: current) is not None, "Invalid record"


@pytest.mark.parametrize(
    "replacement",
    [
        _both_views(
            dc.replace(
                _SAMPLE.client.marker, uid="00000000-0000-4000-8000-000000000001"
            )
        ),
        dc.replace(
            _both_views(dc.replace(_SAMPLE.client.marker, ca="0" * 64)),
            node_ca="0" * 64,
        ),
        dc.replace(
            _SAMPLE,
            port=443,
            client=dc.replace(_SAMPLE.client, endpoint="https://127.0.0.1:443"),
        ),
        dc.replace(
            _SAMPLE, image=dc.replace(_SAMPLE.image, manifest="sha256:" + "0" * 64)
        ),
        dc.replace(
            _SAMPLE,
            image_id="0" * 64,
            image=dc.replace(_SAMPLE.image, image_id="0" * 64),
        ),
    ],
)
def test_consistent_decoy(replacement: b.Observation) -> None:
    """A fresh plausible creation does not authorize replacing a recorded target."""
    decoy = b.confirm_agreement(_REQUEST, _ORIGIN, replacement, replacement)
    assert decoy != _RECORDED.identity, "Control did not change identity"
    current = dc.replace(_LIVE, node=replacement)
    result = guard(_RECORDED, lambda: current)
    assert isinstance(result, Failure), "Decoy accepted"
    assert result.exit == 6, "Unexpected category"


@pytest.mark.parametrize("conflict", ["", "KUBECONFIG", "HELM_KUBECONTEXT", "context"])
def test_select_each_time(tmp_path: Path, conflict: str) -> None:
    """Project both selectors from the same private target immediately before use."""
    path = str(tmp_path / "preview" / "kubeconfig")
    target = ClusterTarget(path, "kind-preview")
    assert publish(target, document(target.context)) is None, (
        "Control publication failed"
    )
    stored = dc.replace(_RECORDED, kubeconfig=path)
    events = []

    def observe() -> Live | Failure:
        """Recheck selection on every observation with no live execution.

        Returns
        -------
        Live | Failure
            Fixture observation or actual selector rejection.
        """
        submitted = {conflict: "foreign"} if events and conflict else {}
        events.append("select")
        selected = select(target, submitted, context=submitted.get("context"))
        if isinstance(selected, Failure):
            return selected
        client = namespace_query(selected, "kube-system")
        helm = release_status(selected, "reports", "ghillie")
        expected = ("--kubeconfig", path, "--context", "kind-preview")
        assert client.argv[3:] == expected, "Unexpected kubectl selectors"
        helm_expected = ("--kubeconfig", path, "--kube-context", "kind-preview")
        assert helm.argv[4:] == helm_expected, "Unexpected Helm selectors"
        events.append("observed")
        return dc.replace(_LIVE, kubeconfig=selected.kubeconfig)

    def issue(record: Recorded) -> None:
        """Check that the only admitted effect receives the selected target."""
        assert record == stored, "Different client dispatched"
        events.append("controlled effect")

    result = dispatch(stored, observe, issue)
    expected = ["select", "observed", "select"]
    if conflict:
        assert isinstance(result, Failure), "Conflicting selector accepted"
        assert result.exit == 6, "Lost policy refusal"
    else:
        expected.extend(("observed", "controlled effect"))
    assert events == expected, "Guard order changed"
