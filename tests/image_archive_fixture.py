"""Build a miniature OCI layout without depending on the production decoder."""

import gzip
import hashlib
import io
import json
import tarfile
from itertools import starmap

type Layer = tuple[bytes, str]
LAYERS: tuple[Layer, ...] = (
    (b"overlay", "layer.v1.tar"),
    (gzip.compress(b"upper", mtime=0), "layer.v1.tar+gzip"),
)


def image_tar(
    name: str,
    *,
    variant: str | None = None,
    layers: tuple[Layer, ...] = LAYERS,
    rootfs: bool = True,
) -> tuple[bytes, str]:
    """Encode the single-image layout independently of the decoder.

    Returns
    -------
    tuple
        Raw tar bytes and the config ID.
    """
    files = {"oci-layout": b'{"imageLayoutVersion":"1.0.0"}'}

    def blob(content: bytes, kind: str) -> dict[str, object]:
        """Describe actual metadata or layer bytes.

        Returns
        -------
        dict
            OCI descriptor.
        """
        key = hashlib.sha256(content).hexdigest()
        files["blobs/sha256/" + key] = content
        return {
            "mediaType": "application/vnd.oci.image." + kind,
            "digest": "sha256:" + key,
            "size": len(content),
        }

    platform: dict[str, object] = {"os": "linux", "architecture": "amd64"}
    if variant:
        platform["variant"] = variant
    if rootfs:
        platform["rootfs"] = {
            "type": "layers",
            "diff_ids": [
                "sha256:" + hashlib.sha256(data).hexdigest()
                for data in (b"overlay", b"upper")
            ],
        }
    config = blob(json.dumps(platform).encode(), "config.v1+json")
    body = {
        "schemaVersion": 2,
        "mediaType": "application/vnd.oci.image.manifest.v1+json",
        "config": config,
        "layers": list(starmap(blob, layers)),
    }
    manifest = blob(json.dumps(body).encode(), "manifest.v1+json")
    manifest["annotations"] = {"org.opencontainers.image.ref.name": name}
    files["index.json"] = json.dumps({
        "schemaVersion": 2,
        "manifests": [manifest],
    }).encode()
    output = io.BytesIO()
    with tarfile.open(fileobj=output, mode="w") as archive:
        folder = tarfile.TarInfo("blobs")
        folder.type = tarfile.DIRTYPE
        archive.addfile(folder)
        for path, content in files.items():
            item = tarfile.TarInfo(path)
            item.size = len(content)
            archive.addfile(item, io.BytesIO(content))
    return output.getvalue(), str(config["digest"])
