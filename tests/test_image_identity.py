"""Protect the image transport boundary with real build-receipt shapes.

Exercise archive selection, runtime observations and scheduled Pod identity.
These are controlled observations. Installed probes separately replay receipts
from the actual Episodic and Ghillie builds recorded in the ExecPlan.
"""

import dataclasses as dc

import pytest
from hypothesis import given
from hypothesis import strategies as st

from khufu.adapters.image_declaration import argument_digest, local_tag
from khufu.domain import image_identity as im
from khufu.domain.image_export import Export, Manifest, select_platform_manifest
from khufu.domain.image_nodes import Inventory, Node
from khufu.domain.image_receipts import ImageReceipt, Phase
from khufu.domain.images import ImagePlan, Inputs
from khufu.domain.ledger import Digest

_PLATFORM = "linux/amd64"
_CONFIG = "sha256:" + "a" * 64
_MANIFEST = "sha256:" + "b" * 64
_OTHER = "sha256:" + "c" * 64
_INPUTS = Inputs(_PLATFORM, "Dockerfile")
_PLAN = ImagePlan(
    "1" * 64, "2" * 32, _INPUTS, local_tag("2" * 32), argument_digest(_INPUTS)
)
_BUILD = dc.replace(
    ImageReceipt.reserve(_PLAN), phase=Phase.SUCCEEDED, identity=_CONFIG
)
_ARCHIVE = Digest.of(b"complete archive")
_SELECTED = Manifest(_PLATFORM, _MANIFEST, _CONFIG)
_OTHER_PLATFORM = Manifest("linux/arm64", _OTHER, "sha256:" + "d" * 64)
_EXPORT = Export(_BUILD, _BUILD.name, _CONFIG, _ARCHIVE, (_OTHER_PLATFORM, _SELECTED))
_A = Node("preview-control-plane", "1" * 64, _PLATFORM)
_B = Node("preview-worker", "2" * 64, _PLATFORM)
_NODES = (_A, _B)
_REF = "localhost/khufu/build@" + _MANIFEST
_POD = im.Pod(_A.name, _BUILD.name, "Never", _REF)


def _seen(node: Node) -> Inventory:
    """Simulate a successful load with an unrelated first repository digest.

    Returns
    -------
    Inventory
        Matching import and CRI observations.
    """
    return Inventory(
        node,
        loaded=True,
        tag=_BUILD.name,
        config=_CONFIG,
        references=("other@" + _OTHER, _REF),
    )


def _imports() -> im.Imports:
    """Capture a complete inventory.

    Returns
    -------
    im.Imports
        Both nodes verified in reverse order.
    """
    return im.Imports(_EXPORT, _NODES, (_seen(_B), _seen(_A)), _ARCHIVE)


def test_pod_identity() -> None:
    """Bind the scheduled Pod to the config through the selected manifest."""
    report = _imports()
    assert report.export.selected == _SELECTED, "Selected another platform"
    assert report.complete, "Incomplete import"
    assert not report.failed, "Incorrect failed node"
    assert report.verified == _NODES, "Lost snapshot order"
    assert report.deployable((_B, _A)), "Order changed membership"
    proof = report.verify_pod(_POD, _NODES)
    assert proof.node == _A, "Pod assigned to the wrong node"
    assert proof.pod.image_id == _REF, "Lost Pod observation"
    assert proof.manifest == _SELECTED, "Wrong platform mapping"
    assert proof.runtime_id == _CONFIG, "Wrong runtime identity"
    assert proof.pod.image == _BUILD.name, "Lost qualified image"


@pytest.mark.parametrize("phase", [Phase.RESERVED, Phase.DISPATCHING, Phase.FAILED])
def test_unconfirmed_build(phase: Phase) -> None:
    """Only a successful frozen build can supply an export identity."""
    receipt = dc.replace(_BUILD, phase=phase, identity=None)
    with pytest.raises(im.ImageMismatchError):
        dc.replace(_EXPORT, build=receipt)


@pytest.mark.parametrize(
    "manifests",
    [
        (),
        (_OTHER_PLATFORM,),
        (_SELECTED, _SELECTED),
        (dc.replace(_SELECTED, config=_OTHER),),
        (dc.replace(_SELECTED, digest="sha256:beef"),),
    ],
)
def test_manifest_selection(manifests: tuple[Manifest, ...]) -> None:
    """Reject missing, ambiguous or contradictory platform descriptors."""
    with pytest.raises(im.ImageMismatchError):
        dc.replace(_EXPORT, manifests=manifests)


def test_export() -> None:
    """Immutable verification precedes import, including a changed local tag."""
    with pytest.raises(im.ImageMismatchError):
        dc.replace(_EXPORT, name="localhost/khufu/build:stale")
    with pytest.raises(im.ImageMismatchError):
        dc.replace(_EXPORT, local_id=_OTHER)
    _EXPORT.check_archive(Digest.of(b"complete archive"))
    with pytest.raises(im.ImageMismatchError):
        _EXPORT.check_archive(Digest.of(b"partial archive"))


@pytest.mark.parametrize(
    "bad",
    [
        dc.replace(_seen(_B), loaded=False),
        dc.replace(_seen(_B), tag="localhost/khufu/build:other"),
        dc.replace(_seen(_B), config=_OTHER),
        dc.replace(_seen(_B), references=("localhost/khufu/build@" + _OTHER,)),
        dc.replace(_seen(_B), references=(_MANIFEST,)),
        dc.replace(_seen(_B), references=("foreign/app@" + _MANIFEST,)),
    ],
)
def test_partial(bad: Inventory) -> None:
    """The successful first node remains visible but cannot authorize a Pod."""
    report = im.Imports(_EXPORT, _NODES, (_seen(_A), bad), _ARCHIVE)
    assert report.verified == (_A,), "Lost successful node"
    assert report.failed == (_B,), "Missing failed node"
    assert not report.deployable(_NODES), "Partial import accepted"
    with pytest.raises(im.ImageMismatchError):
        report.verify_pod(_POD, _NODES)


@pytest.mark.parametrize(
    "pod",
    [
        dc.replace(_POD, image_id=""),
        dc.replace(_POD, image_id=_BUILD.name),
        dc.replace(_POD, image_id="localhost/khufu/build@" + _OTHER),
        dc.replace(_POD, image="localhost/khufu/build:other"),
        dc.replace(_POD, node="foreign"),
        dc.replace(_POD, pull_policy="Always"),
        dc.replace(_POD, pull_policy="IfNotPresent"),
    ],
)
def test_pod_mismatch(pod: im.Pod) -> None:
    """Tag equality, missing evidence and unverified pull policies never suffice."""
    with pytest.raises(im.ImageMismatchError):
        _imports().verify_pod(pod, _NODES)


@pytest.mark.parametrize(
    "current",
    [
        (),
        (_A,),
        (_A, _B, _B),
        (_A, _B, Node("new", "3" * 64, _PLATFORM)),
        (_A, dc.replace(_B, container="4" * 64)),
        (_A, dc.replace(_B, platform="linux/arm64")),
    ],
)
def test_scheduler_drift(current: tuple[Node, ...]) -> None:
    """Membership must be rechecked immediately before the creation effect."""
    report = _imports()
    assert not report.deployable(current), "Stale snapshot permitted deployment"
    with pytest.raises(im.ImageMismatchError):
        report.verify_pod(_POD, current)


@pytest.mark.parametrize(
    "nodes",
    [
        (),
        (_A, _A),
        (_A, dc.replace(_B, container=_A.container)),
        (dc.replace(_A, container="short"),),
    ],
)
def test_bad_target(nodes: tuple[Node, ...]) -> None:
    """Reject ambiguous or empty snapshots before comparing inventory."""
    with pytest.raises(im.ImageMismatchError):
        im.Imports(_EXPORT, nodes, (), _ARCHIVE)


@pytest.mark.parametrize(
    "unexpected", [_seen(_A), _seen(dc.replace(_B, container="4" * 64))]
)
def test_unexpected_report(unexpected: Inventory) -> None:
    """Duplicate or foreign reports cannot substitute for a missing node."""
    with pytest.raises(im.ImageMismatchError):
        im.Imports(_EXPORT, _NODES, (_seen(_A), unexpected), _ARCHIVE)


@given(st.lists(st.sampled_from(("missing", "wrong", "good")), min_size=1, max_size=12))
def test_all_nodes(states: list[str]) -> None:
    """Completion is equivalent to exact coverage by successful observations."""
    nodes = tuple(
        Node(f"worker-{i}", f"{i:064x}", _PLATFORM) for i in range(len(states))
    )
    observed = tuple(
        dc.replace(_seen(n), loaded=s == "good")
        for n, s in zip(nodes, states, strict=True)
        if s != "missing"
    )
    report = im.Imports(_EXPORT, nodes, observed, _ARCHIVE)
    expected = {n for n, state in zip(nodes, states, strict=True) if state == "good"}
    assert report.matched_nodes() == expected, "Incorrect node identities"
    assert report.complete == all(s == "good" for s in states), (
        "Accepted incomplete import"
    )
    assert len(report.verified) == states.count("good"), "Incorrect node outcome count"


def test_changed_export_blocks_import() -> None:
    """Matching runtime IDs cannot repair a digest mismatch before import."""
    with pytest.raises(im.ImageMismatchError, match="archive"):
        dc.replace(_imports(), measured=Digest.of(b"mutated archive"))


def test_wrong_node_platform() -> None:
    """A selected manifest cannot qualify another platform's nodes."""
    foreign = dc.replace(_B, platform="linux/arm64")
    report = im.Imports(_EXPORT, (foreign,), (_seen(foreign),), _ARCHIVE)
    assert report.failed == (foreign,), "Wrong platform accepted"


def test_reject_mutable_inventory() -> None:
    """Late list mutation cannot change the node used to construct a proof."""
    mutable: list[Inventory] = [_seen(_A), _seen(_B)]
    with pytest.raises(im.ImageMismatchError, match="immutable"):
        dc.replace(_imports(), observed=mutable)


def test_single_node_mapping() -> None:
    """A CRI repository match must retain the config of the same record."""
    seen = _seen(_A)
    assert seen.matches_export(_EXPORT), "Valid CRI mapping refused"
    assert not dc.replace(seen, config=_OTHER).matches_export(_EXPORT), (
        "Trusted tag alone"
    )


@given(st.permutations((_OTHER_PLATFORM, _SELECTED)))
def test_platform_order(entries: list[Manifest]) -> None:
    """Descriptor ordering is independent of OCI platform selection."""
    assert select_platform_manifest(_BUILD, tuple(entries)) == _SELECTED, (
        "Selected by position"
    )
