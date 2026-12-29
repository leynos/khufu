"""Check the archive decoder against corrupt metadata and platform variants."""

import tarfile
import typing as typ
from unittest import mock

import pytest
from image_archive_fixture import image_tar

from khufu.adapters.oci_archive import decode
from khufu.domain.image_export import ImageMismatchError

if typ.TYPE_CHECKING:
    from pathlib import Path


@pytest.mark.parametrize(
    "change", ["tag", "layer", "config", "truncated", "length", "manifest"]
)
def test_corrupt(tmp_path: Path, change: str) -> None:
    """Changing even one byte of an indirect blob must prevent import."""
    name = "localhost/test:preview"
    data, _ = image_tar(name)
    before, after = {
        "tag": (name.encode(), b"x" * len(name)),
        "layer": (b"overlay", b"Overlay"),
        "config": (b"amd64", b"arm64"),
        "truncated": (data, b"x"),
        "length": (b'"size": 7', b'"size": 8'),
        "manifest": (b'"layers"', b'"Layers"'),
    }[change]
    damaged = data.replace(before, after)
    assert damaged != data, "Unexercised mutation"
    path = tmp_path / "damaged.tar"
    path.write_bytes(damaged)
    with path.open("rb") as stream, pytest.raises(ImageMismatchError):
        decode(stream, name)


def test_variant(tmp_path: Path) -> None:
    """The config establishes a variant even when the index omits it."""
    name = "localhost/test:variant"
    content, config = image_tar(name, variant="v3")
    path = tmp_path / "variant.tar"
    path.write_bytes(content)
    with path.open("rb") as stream:
        measured = decode(stream, name)
        assert measured.config == config, "Wrong config"
        assert measured.platform == "linux/amd64/v3", "Dropped variant"
        with (
            mock.patch.object(tarfile.TarFile, "extractfile", return_value=None),
            pytest.raises(ImageMismatchError),
        ):
            decode(stream, name)
