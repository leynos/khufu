"""Supply the same local build input to engine and archive checks."""

import typing as typ

from khufu.adapters.frozen import Frozen, freeze
from khufu.domain.images import Inputs

if typ.TYPE_CHECKING:
    from pathlib import Path


def scratch_image(tmp_path: Path) -> Frozen:
    """Stage an input outside its source tree.

    Returns
    -------
    Frozen
        A verified input with no prior build.
    """
    root = tmp_path / "source"
    root.mkdir()
    (root / "Dockerfile").write_bytes(b"FROM scratch\n")
    return freeze(root, tmp_path, Inputs("linux/amd64", "Dockerfile"))
