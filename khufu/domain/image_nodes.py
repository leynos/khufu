"""Validate schedulable node identities and individual CRI reports.

Imports uses these checks to distinguish an actual provider container from a
reused node name. Inventory compares exactly one imported image with the
selected archive descriptor before any Pod can rely on it.
"""

import dataclasses as dc
import re
import typing as typ

if typ.TYPE_CHECKING:
    from khufu.domain.image_export import Export


@dc.dataclass(frozen=True, slots=True)
class Node:
    """A schedulable node qualified by its full provider ID and platform."""

    name: str
    container: str
    platform: str


@dc.dataclass(frozen=True, slots=True)
class Inventory:
    """One load outcome with the tag, CRI ID and repoDigests of one image."""

    node: Node
    _: dc.KW_ONLY
    loaded: bool
    tag: str
    config: str
    references: tuple[str, ...] = dc.field(repr=False)

    def matches_export(self, export: Export) -> bool:
        """Require load success and the exact repository and config mapping.

        Returns
        -------
        bool
            For example, an unrelated digest in first position is harmless.
        """
        return all((
            self.loaded is True,
            self.node.platform == export.selected.platform,
            self.tag == export.name,
            self.config == export.selected.config,
            isinstance(self.references, tuple) and export.reference in self.references,
        ))


def unique(nodes: tuple[Node, ...]) -> bool:
    """Check that names and provider identities form a nonempty bijection.

    Returns
    -------
    bool
        False for aliases, short IDs or duplicate rows.
    """
    names = {node.name for node in nodes}
    containers = {node.container for node in nodes}
    return all((
        bool(nodes),
        len(names) == len(nodes) == len(containers),
        all(
            re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", name)
            for name in names
        ),
        all(re.fullmatch(r"[a-f0-9]{64}", value) for value in containers),
    ))
