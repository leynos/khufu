"""Private non-forking entry for exactly one supervised freeze.

The supervisor starts this module in a separate process. The child waits for
the parent to pin the first copy before it can finish staging.
"""

import json
import os
import socket
import struct
import sys
import uuid
from pathlib import Path

from khufu.adapters import stage_peer
from khufu.adapters.frozen import _Allocation, _freeze
from khufu.domain.images import Inputs


def _run(*, timeout: int = stage_peer.STAGE_SECONDS) -> None:
    """Accept the bounded stage request only from the launching supervisor."""
    with socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET) as peer:
        peer.settimeout(timeout)
        peer.connect("\0" + uuid.UUID(sys.argv[1]).hex)
        pid, uid, _ = struct.unpack(
            "3i", peer.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12)
        )
        if pid != os.getppid() or uid != os.geteuid():
            return
        src, root, nonce, platform, recipe, args = json.loads(
            peer.recv(stage_peer.MAX_BYTES + 1)
        )
        settings = Inputs(platform, recipe, tuple((k, v) for k, v in args))
        _freeze(
            Path(src),
            Path(root),
            settings,
            _Allocation(
                lambda: uuid.UUID(nonce), lambda: stage_peer.await_release(peer, nonce)
            ),
        )


if __name__ == "__main__":
    _run()
