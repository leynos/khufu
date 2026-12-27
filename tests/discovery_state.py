"""Compare checkout contents without treating atime changes as writes."""

import typing as typ

if typ.TYPE_CHECKING:
    from pathlib import Path


def checkout_state(root: Path) -> dict[Path, bytes | None]:
    """Record entries and contents without access times.

    Returns
    -------
    dict[Path,bytes|None]
        Files and directories under the fixture.
    """
    return {p: p.read_bytes() if p.is_file() else None for p in root.rglob("*")}
