"""Binary transport checks independent of archive decoding."""

import asyncio
import os
import typing as typ
from unittest import mock

import pytest
from cmd_mox import CmdMox

from khufu.adapters.commands import image_transfer
from khufu.adapters.frozen import freeze
from khufu.domain.image_export import ImageMismatchError
from khufu.domain.images import Inputs

if typ.TYPE_CHECKING:
    from pathlib import Path

    from khufu.domain.images import ImagePlan


def _plan(tmp_path: Path) -> ImagePlan:
    """Freeze the minimal source used by both command controls.

    Returns
    -------
    ImagePlan
        A single local image with a scratch recipe.
    """
    source = tmp_path / "source"
    source.mkdir()
    (source / "Dockerfile").write_bytes(b"FROM scratch")
    return freeze(source, tmp_path, Inputs("linux/amd64", "Dockerfile")).plan


@pytest.mark.parametrize("failure", ["none", "short", "full", "exit"])
def test_stream(
    tmp_path: Path, failure: str, capfd: pytest.CaptureFixture[str]
) -> None:
    """An incomplete save cannot authorize an import or echo either stream."""
    plan = _plan(tmp_path)
    payload = "héllo\r\n" * 5
    with (
        CmdMox() as mox,
        (tmp_path / "data").open("w+b") as raw,
        os.fdopen(os.dup(raw.fileno()), "rb") as output,
    ):
        mox.mock("podman").with_args(
            "--remote=false", "save", "--quiet", "--format", "oci-archive", plan.name
        ).with_stdin("").returns(
            stdout=payload, stderr="private", exit_code=int(failure == "exit")
        )
        mox.replay()
        match failure:
            case "none":
                asyncio.run(image_transfer.save(plan, output))
                assert output.read() == payload.encode(), "Binary stream changed"
            case "short" | "full":
                with (
                    mock.patch.object(
                        image_transfer,
                        "_write",
                        return_value=1,
                        side_effect=OSError if failure == "full" else None,
                    ),
                    pytest.raises(ImageMismatchError, match="export failed"),
                ):
                    asyncio.run(image_transfer.save(plan, output))
            case _:
                with pytest.raises(ImageMismatchError, match="export failed"):
                    asyncio.run(image_transfer.save(plan, output))
    out, err = capfd.readouterr()
    assert "private" not in err, "Unexpected diagnostic"
    assert "héllo" not in out, "Unexpected echo"


def test_observers(tmp_path: Path) -> None:
    """Line observers must never receive archive bytes."""
    plan = _plan(tmp_path)
    with (
        mock.patch.object(image_transfer, "get_context") as context,
        (tmp_path / "source" / "Dockerfile").open("rb") as stream,
    ):
        context.return_value.observe_hooks = (mock.Mock(),)
        with pytest.raises(ImageMismatchError, match="observers"):
            asyncio.run(image_transfer.save(plan, stream))
        context.return_value.observe_hooks[0].assert_not_called()
