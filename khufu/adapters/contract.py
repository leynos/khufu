"""Provide filesystem access to a single consumer checkout for discovery.

Checkout implements khufu.ports.contract.ContractSource. Check relative
references with khufu.schemas.contract_fields.checkout_path, then resolve
symlinks and verify containment and file kinds under the canonical root.
"""

import typing as typ

if typ.TYPE_CHECKING:
    from pathlib import Path

from khufu.ports.contract import SourceError
from khufu.schemas.contract_fields import checkout_path


class Checkout:
    """Bind all subsequent reads to the same checkout.

    Examples
    --------
    Checkout(Path("project")).read() reads project/.khufu.toml.
    """

    def __init__(self, root: Path) -> None:
        """Resolve the supplied root once, independently of later cwd changes."""
        self._root = root.resolve()

    def _resolve(self, path: str, *, directory: bool) -> Path:
        """Require a canonical descendant with the expected filesystem kind.

        Returns
        -------
        Path
            The resolved checkout object.

        Raises
        ------
        SourceError
            On escape or a missing or unsuitable input.
        """
        try:
            target = (self._root / path).resolve(strict=True)
        except OSError:
            raise SourceError from None
        if not target.is_relative_to(self._root):
            raise SourceError
        valid = target.is_dir() if directory else target.is_file()
        if not valid:
            raise SourceError
        return target

    def read(self) -> bytes:
        """Read the contract after checking containment.

        Returns
        -------
        bytes
            Raw .khufu.toml contents for the decoder.

        Raises
        ------
        SourceError
            When the declaration cannot be read.
        """
        path = self._resolve(".khufu.toml", directory=False)
        try:
            return path.read_bytes()
        except OSError:
            raise SourceError from None

    def require(self, path: str, *, directory: bool) -> None:
        """Check a reference such as the chart directory without opening it.

        Raises
        ------
        SourceError
            On an absolute path, parent traversal or invalid target.
        """
        if not checkout_path(path):
            raise SourceError
        self._resolve(path, directory=directory)
