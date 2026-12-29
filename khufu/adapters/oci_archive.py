"""Decode the single-image OCI layout produced by local Podman save.

Read named members without extracting paths. Bound metadata in memory, stream
blob hashes and reject ambiguous references before handing bytes to kind.
"""

import hashlib
import json
import re
import tarfile
import typing as typ

from khufu.adapters.ledger_schema import restore_digest
from khufu.domain.image_export import ImageMismatchError, Manifest

if typ.TYPE_CHECKING:
    import io

    from khufu.domain.ledger import Digest


_MAX_METADATA = 4 << 20
_MAX_MEMBERS = 1024
_SCHEMA = 2
_PREFIX = "application/vnd.oci.image."
type Document = dict[str, typ.Any]


def measure(stream: io.BufferedReader) -> Digest:
    """Hash the pinned file from its beginning, including archive padding.

    Returns
    -------
    Digest
        SHA-256 of every byte.
    """
    stream.seek(0)
    return restore_digest(hashlib.file_digest(stream, "sha256").digest())


def _require(condition: object) -> None:
    """Reject missing or contradictory evidence.

    Raises
    ------
    ImageMismatchError
        No private paths or untrusted values enter the diagnostic.
    """
    if not condition:
        msg = "Invalid image archive"
        raise ImageMismatchError(msg)


def _members(archive: tarfile.TarFile) -> dict[str, tarfile.TarInfo]:
    """Index the bounded subset emitted by Podman.

    Returns
    -------
    dict
        Unique file names mapped to their tar entries.
    """
    files = {}
    for count, item in enumerate(archive, 1):
        _require(count <= _MAX_MEMBERS)
        if item.isdir() and item.name in {"blobs", "blobs/sha256"}:
            continue
        _require(item.isfile() and item.name not in files and item.size >= 0)
        files[item.name] = item
    return files


def _document(archive: tarfile.TarFile, item: tarfile.TarInfo) -> Document:
    """Decode bounded JSON such as a manifest or config.

    Returns
    -------
    dict
        One JSON object.
    """
    _require(item.size <= _MAX_METADATA)
    with _reader(archive, item) as stream:
        return json.load(stream)


def _blob(files: dict[str, tarfile.TarInfo], descriptor: Document) -> tarfile.TarInfo:
    """Resolve a verified SHA-256 blob and compare its declared length.

    Returns
    -------
    tarfile.TarInfo
        The exact member for the descriptor.
    """
    algorithm, key = descriptor["digest"].split(":")
    _require(algorithm == "sha256")
    item = files["blobs/sha256/" + key]
    _require(item.size == descriptor["size"])
    return item


def _check_blobs(archive: tarfile.TarFile, files: dict[str, tarfile.TarInfo]) -> None:
    """Hash even layer payloads without loading a layer into memory."""
    for name, item in files.items():
        if name in {"index.json", "oci-layout"}:
            continue
        _require(bool(re.fullmatch(r"blobs/sha256/[0-9a-f]{64}", name)))
        digest = hashlib.sha256()
        with _reader(archive, item) as stream:
            while block := stream.read(1 << 20):
                digest.update(block)
        _require(digest.hexdigest() == name.rsplit("/", 1)[1])


def _reader(archive: tarfile.TarFile, item: tarfile.TarInfo) -> typ.IO[bytes]:
    """Open one regular tar member.

    Returns
    -------
    IO
        A bounded reader for the member.

    Raises
    ------
    ImageMismatchError
        A member cannot supply a regular stream.
    """
    stream = archive.extractfile(item)
    if stream is None:
        raise ImageMismatchError
    return stream


def _decode(archive: tarfile.TarFile, name: str) -> Manifest:
    """Resolve a single tagged descriptor through its config.

    Returns
    -------
    Manifest
        The platform from the actual config, even if the index omits it.
    """
    files = _members(archive)
    _check_blobs(archive, files)
    layout = _document(archive, files["oci-layout"])
    _require(layout["imageLayoutVersion"] == "1.0.0")
    index = _document(archive, files["index.json"])
    _require(index["schemaVersion"] == _SCHEMA)
    (descriptor,) = index["manifests"]
    _require(descriptor["annotations"]["org.opencontainers.image.ref.name"] == name)
    _require(descriptor["mediaType"] == _PREFIX + "manifest.v1+json")
    body = _document(archive, _blob(files, descriptor))
    _require(
        body["schemaVersion"] == _SCHEMA
        and body["mediaType"] == descriptor["mediaType"]
    )
    _require(body["config"]["mediaType"] == _PREFIX + "config.v1+json")
    for layer in body["layers"]:
        _blob(files, layer)
    config = _document(archive, _blob(files, body["config"]))
    platform = config["os"] + "/" + config["architecture"]
    if "variant" in config:
        platform += "/" + config["variant"]
    return Manifest(platform, descriptor["digest"], body["config"]["digest"])


def decode(stream: io.BufferedReader, name: str) -> Manifest:
    """Verify an uncompressed OCI archive for a single qualified tag.

    Returns
    -------
    Manifest
        Independently measured platform manifest and config reference.

    Raises
    ------
    ImageMismatchError
        For truncated, ambiguous or malformed metadata.
    """
    try:
        stream.seek(0)
        with tarfile.open(fileobj=stream, mode="r:") as archive:
            return _decode(archive, name)
    except (
        tarfile.TarError,
        KeyError,
        ValueError,
        TypeError,
        AttributeError,
        RecursionError,
    ):
        msg = "Malformed OCI archive"
        raise ImageMismatchError(msg) from None
