"""Private non-forking entry for exactly one supervised freeze."""

import json
import os
import socket
import struct
import sys
import uuid
from pathlib import Path

from khufu.adapters.frozen import _Allocation, _freeze
from khufu.domain.images import Inputs


def _run() -> None:
    """Accept the bounded stage request only from the launching supervisor."""
    with socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET) as peer:
        peer.settimeout(30)
        peer.connect("\0" + uuid.UUID(sys.argv[1]).hex)
        pid, uid, _ = struct.unpack(
            "3i", peer.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12)
        )
        if pid != os.getppid() or uid != os.geteuid():
            return
        src, root, nonce, platform, recipe, args = json.loads(peer.recv(8193))
        settings = Inputs(platform, recipe, tuple((k, v) for k, v in args))
        _freeze(
            Path(src), Path(root), settings, _Allocation(lambda: uuid.UUID(nonce), peer)
        )


if __name__ == "__main__":
    _run()
