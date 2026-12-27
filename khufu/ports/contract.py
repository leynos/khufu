"""Read-only operations required for application contract discovery."""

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
