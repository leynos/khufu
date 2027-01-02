"""Workspace reads are separate from opening any mapped consumer.

WorkspaceSource lets khufu.application.workspace read a declaration before
opening any applications. Adapters return a khufu.ports.contract.ContractSource
for each mapping, limiting subsequent contract reads to a single checkout.
"""

import typing as typ

if typ.TYPE_CHECKING:
    from khufu.ports.contract import ContractSource


class WorkspaceSource(typ.Protocol):
    """Read one document before granting access to consumer checkouts."""

    def read(self) -> bytes:
        """Load workspace data.

        Returns
        -------
        bytes
            Contents of the selected workspace.
        """
        ...

    def checkout(self, path: str) -> ContractSource:
        """Open an application relative to this workspace.

        Returns
        -------
        ContractSource
            A separately rooted contract reader.
        """
        ...
