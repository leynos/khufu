"""Authenticate the staging peer and exchange the first-copy barrier.

The private socket connects the copier to its supervisor. The handshake
gives the supervisor time to pin the pending directory before work resumes.
"""

import asyncio
import dataclasses as dc
import json
import os
import socket
import struct
import typing as typ

from khufu.adapters.stage_handles import check

if typ.TYPE_CHECKING:
    from pathlib import Path

    from khufu.domain.images import Inputs

MAX_BYTES = 8192

CONNECT_SECONDS = 10
STAGE_SECONDS = 30


async def connect(listener: socket.socket, pid: asyncio.Future[int]) -> socket.socket:
    """Authenticate the local peer before sending workspace information.

    Returns
    -------
    socket.socket
        A private packet stream to the exact child.
    """
    peer, _ = await asyncio.get_running_loop().sock_accept(listener)
    try:
        actual, uid, _ = struct.unpack(
            "3i", peer.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12)
        )
        check(valid=actual == await pid and uid == os.geteuid())
    except BaseException:
        peer.close()
        raise
    return peer


@dc.dataclass(frozen=True, slots=True)
class Request:
    """Bind all staging inputs to one private workspace."""

    source: Path
    root: Path
    settings: Inputs
    nonce: str

    async def handshake(self, peer: socket.socket) -> None:
        """Wait for the exact nonce after the first closed file.

        Raises (from check)
        ------
        ValueError
            For example, an unrelated acknowledgement cannot release a child.
        """
        loop = asyncio.get_running_loop()
        options = self.settings
        data = [
            str(self.source),
            str(self.root),
            self.nonce,
            options.platform,
            options.recipe,
            options.arguments,
        ]
        request = json.dumps(data).encode()
        check(valid=len(request) <= MAX_BYTES)
        await loop.sock_sendall(peer, request)
        ack = await loop.sock_recv(peer, 33)
        check(
            valid=ack == self.nonce.encode(), reason="Missing staging acknowledgement"
        )


def await_release(peer: socket.socket, nonce: str) -> None:
    """Block the staging child until the supervisor pins the partial tree.

    Raises
    ------
    ValueError
        If the parent closes the channel without granting release.
    """
    peer.sendall(nonce.encode())
    if peer.recv(2) != b"+":
        msg = "Stage not released"
        raise ValueError(msg)
