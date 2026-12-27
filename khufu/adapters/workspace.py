"""Local workspace files with explicitly selected sibling checkouts.

WorkspaceFile implements khufu.ports.workspace.WorkspaceSource. It anchors
the selected workspace independently of later working directory changes and
returns a khufu.adapters.contract.Checkout only when discovery requests one.
"""

import typing as typ

from khufu.adapters.contract import Checkout

if typ.TYPE_CHECKING:
    from pathlib import Path


class WorkspaceFile:
    """Anchor a workspace without resolving any application path.

    Examples
    --------
    WorkspaceFile(Path("team/khufu.workspace.toml")) anchors paths in team.
    """

    def __init__(self, path: Path) -> None:
        """Preserve the caller's original directory across subsequent changes."""
        self._file = path.absolute()

    @classmethod
    def locate(cls, path: Path) -> WorkspaceFile | None:
        """Check an explicit path, for example WorkspaceFile.locate(path).

        Returns
        -------
        WorkspaceFile | None
            Only a genuinely absent file yields an empty inventory.

        Filesystem errors other than absence propagate to the caller.
        """
        try:
            path.lstat()
        except FileNotFoundError:
            return None
        return cls(path)

    def read(self) -> bytes:
        """Read only a regular workspace file.

        Returns
        -------
        bytes
            The selected document.

        Raises
        ------
        OSError
            For missing or non-file input.
        """
        if not self._file.is_file():
            msg = "Expected a workspace file"
            raise OSError(msg)
        return self._file.read_bytes()

    def checkout(self, path: str) -> Checkout:
        """Anchor a checkout only after the application service verifies the pin.

        Returns
        -------
        Checkout
            For example, ../demo opens the sibling of the workspace directory.
        """
        return Checkout(self._file.parent / path)
