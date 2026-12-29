"""Define the read-only checkout operations required for discovery.

The application service uses ContractSource to read the contract and check
its inputs. Filesystem details belong to the implementing adapter.
"""

import typing as typ


class SourceError(OSError):
    """The source cannot supply the declaration or a required input."""

    def __init__(self) -> None:
        """Exclude all host paths from refusals."""
        super().__init__("Unavailable checkout input")


class ContractSource(typ.Protocol):
    """Provide one contract and verify the referenced checkout objects."""

    def read(self) -> bytes:
        """Read the contained contract.

        Returns
        -------
        bytes
            The encoded application declaration.

        Raises
        ------
        SourceError
            On an unavailable declaration.
        """
        ...

    def require(self, path: str, *, directory: bool) -> None:
        """Require a contained file or directory, raising SourceError on refusal."""
        ...
