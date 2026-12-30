"""Probe the private packet protocol independently of the child launcher."""

import asyncio
import contextlib
import os
import socket
import sys
import typing as typ
import uuid
from unittest import mock

import pytest

from khufu.adapters import stage_peer
from khufu.adapters._stage_child import _run
from khufu.domain.images import Inputs

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from pathlib import Path


@pytest.mark.parametrize("release", [b"+", b"++", b"-"])
def test_child_release(tmp_path: Path, release: bytes) -> None:
    """Only one exact packet permits copying past the acknowledged file."""
    source = tmp_path / "source"
    source.mkdir()
    (source / "Dockerfile").write_bytes(b"FROM scratch")
    (source / "later").write_bytes(b"other")
    settings = Inputs("linux/amd64", "Dockerfile", (("TARGET", "runtime"),))
    request = stage_peer.Request(source, tmp_path, settings, uuid.uuid4().hex)
    workspace = tmp_path / request.nonce
    asyncio.run(_exchange(request, release))
    [child] = workspace.iterdir()
    assert (child / "Dockerfile").read_bytes() == b"FROM scratch", "Lost first copy"
    if release == b"+":
        assert child.name != "pending", "Publication missing"
        assert (child / "later").read_bytes() == b"other", "Incomplete publication"
    else:
        assert child.name == "pending", "Invalid packet released child"
        assert not (child / "later").exists(), "Copied past barrier"


async def _exchange(request: stage_peer.Request, release: bytes) -> None:
    """Run the child in a thread with only its parent PID observation adapted."""
    loop = asyncio.get_running_loop()
    with (
        _listener() as listener,
        mock.patch.object(os, "getppid", return_value=os.getpid()),
    ):
        pid = loop.create_future()
        pid.set_result(os.getpid())
        child = asyncio.create_task(asyncio.to_thread(_run, timeout=4))
        async with asyncio.timeout(5):
            with await stage_peer.connect(listener, pid) as peer:
                await request.handshake(peer)
                pending = request.root / request.nonce / "pending"
                assert (pending / "Dockerfile").is_file(), "Premature acknowledgement"
                assert not (pending / "later").exists(), "Late acknowledgement"
                await loop.sock_sendall(peer, release)
                if release == b"+":
                    await child
                else:
                    with pytest.raises(ValueError, match="Stage not released"):
                        await child


@pytest.mark.parametrize("wrong_side", ["supervisor", "child"])
def test_foreign_credentials(wrong_side: str) -> None:
    """Each peer rejects a PID other than its expected process before any input."""
    asyncio.run(_foreign(wrong_side))


async def _foreign(wrong_side: str) -> None:
    """Prove rejection closes the peer instead of allowing a handshake."""
    loop = asyncio.get_running_loop()
    with _listener() as listener:
        async with asyncio.timeout(5):
            if wrong_side == "supervisor":
                await asyncio.to_thread(_run, timeout=3)
                peer, _ = await loop.sock_accept(listener)
                with peer:
                    assert await loop.sock_recv(peer, 1) == b"", "Foreign request read"
            else:
                pid = loop.create_future()
                pid.set_result(os.getppid())
                with socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET) as other:
                    other.connect(listener.getsockname())
                    other.settimeout(0)
                    with pytest.raises(ValueError, match="Unsafe"):
                        await stage_peer.connect(listener, pid)
                    assert await loop.sock_recv(other, 1) == b"", "Peer leaked"


@contextlib.contextmanager
def _listener() -> cabc.Generator[socket.socket]:
    """Allocate a private abstract socket without a filesystem path.

    Yields
    ------
    socket.socket
        A bounded listener scoped to one test.
    """
    token = uuid.uuid4().hex
    with (
        socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET) as listener,
        mock.patch.object(sys, "argv", ["child", token]),
    ):
        listener.bind("\0" + token)
        listener.listen(1)
        listener.settimeout(0)
        yield listener


def test_stale_acknowledgement(tmp_path: Path) -> None:
    """Reject an acknowledgement with a valid prefix and an extra packet byte."""
    request = stage_peer.Request(
        tmp_path, tmp_path, Inputs("linux/amd64", "Dockerfile"), uuid.uuid4().hex
    )
    left, right = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
    with left, right:
        left.settimeout(0)
        right.sendall(request.nonce.encode() + b"+")
        with pytest.raises(ValueError, match="acknowledgement"):
            asyncio.run(request.handshake(left))
        assert request.nonce.encode() in right.recv(stage_peer.MAX_BYTES), "No request"
