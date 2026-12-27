"""Provide filesystem access to a single consumer checkout for discovery.

Checkout implements khufu.ports.contract.ContractSource. Check relative
references with khufu.schemas.contract_fields.checkout_path, then resolve
symlinks and verify containment and file kinds under the canonical root.
"""

import typing as typ

if typ.TYPE_CHECKING:
    from pathlib import Path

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
        OSError
            On escape or a missing or unsuitable input.
        """
        target = (self._root / path).resolve(strict=True)
        if not target.is_relative_to(self._root):
            msg = "Path leaves checkout"
            raise OSError(msg)
        valid = target.is_dir() if directory else target.is_file()
        if not valid:
            msg = "Unexpected input kind"
            raise OSError(msg)
        return target

    def read(self) -> bytes:
        """Read the contract after checking containment.

        Returns
        -------
        bytes
            Raw .khufu.toml contents for the decoder.
        """
        return self._resolve(".khufu.toml", directory=False).read_bytes()

    def require(self, path: str, *, directory: bool) -> None:
        """Check a reference such as the chart directory without opening it.

        Raises
        ------
        OSError
            On an absolute path, parent traversal or invalid target.
        """
        if not checkout_path(path):
            msg = "Expected a checkout-relative input"
            raise OSError(msg)
        self._resolve(path, directory=directory)
