"""Narrow privileged operations for application Secret delivery."""

import typing as typ

if typ.TYPE_CHECKING:
    from khufu.domain.bindings import Destination, Origin


class BindingWriter(typ.Protocol):
    """Bind protected payload delivery to the authenticated worker."""

    def read(self, source: Origin) -> tuple[bytes, bytes, str]:
        """Verify application Secret ownership, UID and version before returning.

        Returns
        -------
        tuple[bytes, bytes, str]
            Username, password and database. Redis uses empty user and database.
        """
        ...

    def write(self, destination: Destination, payload: bytes) -> None:
        """Use a protected transport, for example stdin with no command echo."""
        ...

    def restart(self, destination: Destination) -> None:
        """Wait for the consuming workload to observe the new Secret."""
        ...
