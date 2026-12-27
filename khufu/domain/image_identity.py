"""Reconcile build, archive, runtime and Pod identities without running commands.

An Export binds the successful build receipt to inspected archive descriptors.
Imports compares independent CRI observations with every schedulable node.
A later deployment must recheck the authenticated target and scheduling set
before creating Pods. A tag alone never establishes the running image.
"""

import collections
import dataclasses as dc
import typing as typ

from khufu.domain.image_export import ImageMismatchError
from khufu.domain.image_nodes import unique

if typ.TYPE_CHECKING:
    from khufu.domain.image_export import Export, Manifest
    from khufu.domain.image_nodes import Inventory, Node
    from khufu.domain.ledger import Digest


@dc.dataclass(frozen=True, slots=True)
class Pod:
    """The scheduled application container's effective spec and status."""

    node: str
    image: str
    pull_policy: str
    image_id: str


@dc.dataclass(frozen=True, slots=True)
class Proof:
    """Confirmed Pod observation bound to one node and immutable config."""

    node: Node
    pod: Pod
    manifest: Manifest
    runtime_id: str


@dc.dataclass(frozen=True, slots=True)
class Imports:
    """A complete or partial import report for one authenticated node snapshot."""

    export: Export
    nodes: tuple[Node, ...]
    observed: tuple[Inventory, ...]
    measured: Digest
    verified: tuple[Node, ...] = dc.field(init=False)
    failed: tuple[Node, ...] = dc.field(init=False)

    def __post_init__(self) -> None:
        """Retain every missing node as an explicit failure.

        Raises
        ------
        ImageMismatchError
            For a changed archive, an ambiguous snapshot or foreign results.
        """
        self.export.check_archive(self.measured)
        if not isinstance(self.nodes, tuple) or not unique(self.nodes):
            msg = "Invalid scheduling snapshot"
            raise ImageMismatchError(msg)
        successes = self.matched_nodes()
        verified: list[Node] = []
        failed: list[Node] = []
        for node in self.nodes:
            destination = verified if node in successes else failed
            destination.append(node)
        object.__setattr__(self, "verified", tuple(verified))
        object.__setattr__(self, "failed", tuple(failed))

    @property
    def complete(self) -> bool:
        """Check that no required node is missing or unverified.

        Returns
        -------
        bool
            For example, one failed import blocks all deployment.
        """
        return not self.failed

    def deployable(self, current: tuple[Node, ...]) -> bool:
        """Recheck scheduling membership immediately before the creation effect.

        Returns
        -------
        bool
            A reordered snapshot is equivalent but a replaced node blocks use.
        """
        return self.complete and collections.Counter(current) == collections.Counter(
            self.nodes
        )

    def verify_pod(self, pod: Pod, current: tuple[Node, ...]) -> Proof:
        """Resolve a scheduled Pod's imageID against the imported image.

        Returns
        -------
        Proof
            Public evidence for this container on this specific provider node.

        Raises
        ------
        ImageMismatchError
            For example, a stale Pod, rescheduled target or tag-only status.
        """
        if not all((
            self.deployable(current),
            pod.image == self.export.name,
            pod.pull_policy == "Never",
            pod.image_id == self.export.reference,
        )):
            msg = "Unverified Pod image"
            raise ImageMismatchError(msg)
        for item in self.observed:
            if item.node.name == pod.node:
                return Proof(item.node, pod, self.export.selected, item.config)
        msg = "Pod scheduled outside the verified set"
        raise ImageMismatchError(msg)

    def matched_nodes(self) -> set[Node]:
        """Require one unambiguous observation for each reported node.

        Returns
        -------
        set[Node]
            Nodes with both a successful load and matching inventory.

        Raises
        ------
        ImageMismatchError
            Duplicate or foreign inventory cannot be mapped to this snapshot.
        """
        if type(self.observed) is not tuple:
            msg = "Expected immutable node observations"
            raise ImageMismatchError(msg)
        indexed = {item.node: item for item in self.observed}
        if len(indexed) != len(self.observed) or not indexed.keys() <= set(self.nodes):
            msg = "Unexpected node inventory"
            raise ImageMismatchError(msg)
        return {n for n, item in indexed.items() if item.matches_export(self.export)}
