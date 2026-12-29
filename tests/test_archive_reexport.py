"""Prevent mutations while an external reader may still hold the archive."""

import asyncio
import typing as typ
from unittest import mock

import pytest

from khufu.adapters.commands import image_transfer
from khufu.domain.image_export import ImageMismatchError
from tests import test_archive_settlement as settlement
from tests.test_archive_recovery import prepared as prepared

if typ.TYPE_CHECKING:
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
