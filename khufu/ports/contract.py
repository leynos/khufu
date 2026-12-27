"""Define the read-only checkout operations required for discovery.

The application service uses ContractSource to read the contract and check
its inputs. Filesystem details belong to the implementing adapter.
"""

import typing as typ


class ContractSource(typ.Protocol):
    """Provide one contract and verify the referenced checkout objects."""

    def read(self) -> bytes:
        """Read the contained contract.

        Returns
        -------
        bytes
            Contents of .khufu.toml.
        """
        ...

    def require(self, path: str, *, directory: bool) -> None:
        """Require a contained file or directory, raising OSError on refusal."""
        ...
