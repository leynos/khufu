"""Classify Linux ledger mounts by the mount ID of the opened object.

Keep mount-table decoding independent of ledger path and ownership policy.
"""

import os
from pathlib import Path


def is_local(path: Path) -> bool:
    """Identify the actual mount, including bind mounts, via a file descriptor.

    For example, is_local(state) rejects an unsupported network mount.

    Returns
    -------
    bool
        Whether a known local filesystem backs this path.
    """
    fd = os.open(path, os.O_PATH | os.O_NOFOLLOW)
    try:
        info = Path(f"/proc/self/fdinfo/{fd}").read_text(encoding="utf-8").splitlines()
        ids = {line.split()[1] for line in info if line.startswith("mnt_id:")}
        mounts = Path("/proc/self/mountinfo").read_text(encoding="utf-8").splitlines()
        kinds = [
            line.split(" - ")[1].split()[0] for line in mounts if line.split()[0] in ids
        ]
        return len(kinds) == 1 and kinds[0] in {"ext4", "xfs", "btrfs", "f2fs", "zfs"}
    finally:
        os.close(fd)
