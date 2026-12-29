"""Drive the installed staging adapter through supervised process loss."""

import asyncio
import os
import shutil
import signal
import typing as typ
from unittest import mock

import pytest

from khufu.adapters import supervised_stage as stage
from khufu.domain.images import Inputs

if typ.TYPE_CHECKING:
    from pathlib import Path

_SETTINGS = Inputs("linux/amd64", "Dockerfile")
_BYTES = b"FROM scratch\n"


@pytest.fixture
def source(tmp_path: Path) -> Path:
    """Supply a context with a known first copied file.

    Returns
    -------
    Path
        The private fixture root.
    """
    recipe = tmp_path / "source" / _SETTINGS.recipe
    recipe.parent.mkdir()
    recipe.write_bytes(_BYTES)
    recipe.with_name("second").write_bytes(b"later")
    return recipe.parent


def test_missing_barrier(source: Path) -> None:
    """A missing recipe leaves no authority to discard."""
    (source / "Dockerfile").unlink()

    async def check() -> None:
        """Require a refusal before receiving a ticket."""
        with pytest.raises(ValueError, match="acknowledgement"):
            async with stage.supervise(source, source.parent, _SETTINGS):
                pytest.fail("Missing receipt accepted")

    asyncio.run(check())


def _replace(pending: Path, case: str, other: Path) -> Path:
    """Change one reservation while retaining the original bytes.

    Returns
    -------
    Path
        The moved original or the original in place.
    """
    if case in {"root", "owner", "pending"}:
        target = {
            "root": pending.parents[1],
            "owner": pending.parent,
            "pending": pending,
        }
        old = target[case]
        moved = old.rename(pending.parents[2] / "saved")
        shutil.copytree(moved, old)
        return moved / pending.relative_to(old)
    if case == "link":
        saved = pending.rename(pending.parents[2] / "saved")
        pending.symlink_to(other)
        return saved
    if case == "mode":
        pending.chmod(0o755)
    if case == "sibling":
        (pending.parent / "extra").mkdir()
    return pending


@pytest.mark.parametrize(
    "case", ["loss", "root", "owner", "pending", "link", "sibling", "mode", "uid"]
)
def test_supervised_loss(source: Path, case: str) -> None:
    """A lost child cannot supply a receipt for its surviving neighbour."""
    asyncio.run(_exercise(source, case))


async def _exercise(source: Path, case: str) -> None:
    """Pin concurrent writers before losing exactly one child."""
    async with (
        stage.supervise(source, source.parent, _SETTINGS) as lost,
        stage.supervise(source, source.parent, _SETTINGS) as live,
    ):
        pending = lost.pending
        assert (pending / "Dockerfile").read_bytes() == _BYTES, "Missing first copy"
        assert not (pending / "second").exists(), "No copy barrier"
        with pytest.raises(ValueError, match="unconfirmed"):
            lost.discard_partial()
        os.kill(lost.pid, signal.SIGKILL)
        assert await lost.wait_for_stager() == -signal.SIGKILL, (
            "Unexpected child status"
        )
        with pytest.raises(ValueError, match="unconfirmed"):
            live.discard_partial()
        before = live.pending.stat()
        published = await live.publish_stage()
        assert os.path.samestat(before, published.stage.stat()), "Replaced neighbour"
        with pytest.raises(ValueError, match="unconfirmed"):
            live.discard_partial()
        saved = _replace(pending, case, published.stage)
        if case == "loss":
            lost.discard_partial()
            assert not pending.exists(), "Leaked partial stage"
            with pytest.raises(ValueError, match="unconfirmed"):
                lost.discard_partial()
        else:
            uid = os.geteuid() + (case == "uid")
            with (
                mock.patch.object(os, "geteuid", return_value=uid),
                pytest.raises(ValueError, match="Unsafe"),
            ):
                lost.discard_partial()
            assert (saved / "Dockerfile").read_bytes() == _BYTES, "Lost original"
            assert (pending / "Dockerfile").read_bytes() == _BYTES, "Lost replacement"
        published.verify()


def test_expired_ticket(source: Path) -> None:
    """A closed session must not authorize later removal after descriptor reuse."""

    async def close() -> None:
        """Leave the workspace intact even after a confirmed child death."""
        refused = mock.Mock(side_effect=OSError("closed sink"))
        async with stage.supervise(
            source, source.parent, _SETTINGS, on_refusal=refused
        ) as ticket:
            os.kill(ticket.pid, signal.SIGKILL)
            assert await ticket.wait_for_stager() == -signal.SIGKILL, (
                "Missing termination"
            )
        with pytest.raises(ValueError, match="unconfirmed"):
            ticket.discard_partial()
        refused.assert_called_once_with()
        assert ticket.pending.is_dir(), "Automatic cleanup"

    asyncio.run(close())
