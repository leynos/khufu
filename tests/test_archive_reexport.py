"""Prevent mutations while an external reader may still hold the archive."""

import asyncio
import os
import typing as typ
from unittest import mock

import pytest

from khufu.adapters import oci_archive
from khufu.adapters.commands import image_transfer
from khufu.adapters.ledger import ledger
from khufu.application.archive_cleanup import ArchiveJournal, managed
from khufu.application.jobs import recover
from khufu.domain import jobs
from khufu.domain.image_export import Export, ImageMismatchError
from khufu.domain.ledger import Digest, LedgerError
from tests import job_fixture as graph
from tests import test_archive_recovery as recovery
from tests import test_archive_settlement as settlement
from tests.image_archive_fixture import image_tar
from tests.test_archive_recovery import prepared as prepared

if typ.TYPE_CHECKING:
    from pathlib import Path

    from khufu.adapters.image_archive import Archive


@pytest.mark.parametrize("result", [None, True, False])
def test_reexport(prepared: Archive, *, result: bool | None) -> None:
    """Neither an active load nor a returned command allows another export."""

    async def attempt(*_args: object) -> bool:
        """Observe both effects independently of the refusal message.

        Returns
        -------
        bool
            Controlled load success after checking the active guard.
        """
        with (
            mock.patch.object(image_transfer, "inspect") as inspect,
            mock.patch.object(image_transfer, "save") as save,
        ):
            with pytest.raises(ImageMismatchError, match="Unresolved archive reader"):
                await prepared.export()
            inspect.assert_not_called()
            save.assert_not_called()
        return True

    command = mock.AsyncMock(return_value=result)
    if result is None:
        command.configure_mock(side_effect=attempt)
    with prepared.reserve(), mock.patch.object(image_transfer, "load", command):
        export = settlement._measured(prepared)
        loaded = asyncio.run(prepared.load(export, "demo", settlement._NODE))
        command.assert_awaited_once()
        if result is not None:
            assert loaded is result, "Wrong command result"
            asyncio.run(attempt())


async def _refuse_writer(archive: Archive) -> None:
    """Reject another writer on a spent reservation."""
    with pytest.raises(ImageMismatchError, match="Archive export already attempted"):
        await archive.export()


@pytest.mark.parametrize("pause", ["inspect", "first", "second"])
def test_writer_order(tmp_path: Path, prepared: Archive, pause: str) -> None:
    """Suspend inspection or save before writing and try the opposing operation."""
    directory = tmp_path / "db"
    data, _ = image_tar(prepared.build.name)

    with ledger(directory) as store:
        with managed(store, recovery._worker(directory), graph.STEP, prepared):
            asyncio.run(_writer_order(prepared, pause, data))
        recovery._assert_receipt(store, recover(store, graph.JOB).attempts[-1], data)


async def _writer_order(prepared: Archive, pause: str, data: bytes) -> None:
    """Require a single writer and an intact first export."""

    async def check(*_args: object) -> None:
        """Attempt re-entry during the first await."""
        if pause == "inspect":
            assert inspect.await_count == 1, "Two writers entered inspection"
            await _refuse_writer(prepared)

    async def save(*_args: object) -> None:
        """Yield to another writer or a reader before changing the bytes."""
        if writer.await_count == 1:
            if pause == "first":
                await _refuse_writer(prepared)
            os.write(prepared._owned().fileno(), data)
        elif pause == "second":
            loaded = await prepared.load(first, "demo", settlement._NODE)
            assert loaded, "Reader did not enter"
            reader.assert_awaited_once()
            pytest.fail("Reader entered while a second save was suspended")
        else:
            pytest.fail("Two writers entered save")

    with (
        mock.patch.object(image_transfer, "inspect", side_effect=check) as inspect,
        mock.patch.object(image_transfer, "save", side_effect=save) as writer,
        mock.patch.object(image_transfer, "load", return_value=True) as reader,
    ):
        first = await prepared.export()
        if pause == "second":
            await _refuse_writer(prepared)
        inspect.assert_awaited_once()
        writer.assert_awaited_once()
        reader.assert_not_called()
        assert first.archive == Digest.of(data), "Wrong first export"
        assert prepared._descriptor_path().read_bytes() == data, "Bytes changed"


@pytest.mark.parametrize("failure", ["cancel", "journal"])
def test_failed_writer(tmp_path: Path, prepared: Archive, failure: str) -> None:
    """Neither cancellation nor lost evidence authorizes load or another writer."""
    directory = tmp_path / "db"
    data, _ = image_tar(prepared.build.name)
    with (
        ledger(directory) as store,
        managed(store, recovery._worker(directory), graph.STEP, prepared),
        mock.patch.object(image_transfer, "inspect") as inspect,
        mock.patch.object(image_transfer, "save") as save,
        mock.patch.object(image_transfer, "load") as reader,
        mock.patch.object(
            ArchiveJournal, "evidence", side_effect=LedgerError
        ) as record,
    ):
        os.write(prepared._owned().fileno(), data)
        if failure == "cancel":
            save.configure_mock(side_effect=asyncio.CancelledError)
            with pytest.raises(asyncio.CancelledError):
                asyncio.run(prepared.export())
            record.assert_not_called()
        else:
            with pytest.raises(LedgerError):
                asyncio.run(prepared.export())
            record.assert_called_once()
        plan = prepared.frozen.plan
        manifest = oci_archive.decode(prepared._owned(), plan.name)
        candidate = Export(
            prepared.build,
            plan.name,
            prepared.build.identity or "",
            Digest.of(data),
            (manifest,),
        )
        with pytest.raises(ImageMismatchError, match="Mismatched import"):
            asyncio.run(prepared.load(candidate, "demo", settlement._NODE))
        reader.assert_not_called()
        asyncio.run(_refuse_writer(prepared))
        inspect.assert_awaited_once()
        save.assert_awaited_once()
        assert prepared._descriptor_path().read_bytes() == data, "Changed bytes"
        attempt = recover(store, graph.JOB).attempts[-1]
        event = jobs.effect_event(graph.JOB, attempt.intent)
        assert not store.artefacts(event.event), "Unexpected export receipt"
