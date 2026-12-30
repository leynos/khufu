"""Prepare anonymous, single-use stdin for a worker's Secret create operation."""

import base64
import contextlib
import json
import os
import secrets
import typing as typ

if typ.TYPE_CHECKING:
    import collections.abc as cabc

    from khufu.domain.session_keys import Scope


def _document(scope: Scope) -> bytes:
    """Generate one Opaque Secret directly for transport.

    Returns
    -------
    bytes
        For example, session_key decodes to 64 raw bytes in a mounted file.
    """
    encoded = base64.b64encode(secrets.token_bytes(64)).decode("ascii")
    document = {
        "apiVersion": "v1",
        "kind": "Secret",
        "metadata": {"namespace": scope.namespace, "name": scope.name},
        "type": "Opaque",
        "data": {"session_key": encoded},
    }
    return json.dumps(document, separators=(",", ":")).encode("ascii")


@contextlib.contextmanager
def session_input(scope: Scope) -> cabc.Generator[typ.BinaryIO]:
    """Supply stdin only during the create operation.

    Yields
    ------
    BinaryIO
        For example, pass the read end as the create command's stdin.
    """
    # Two 63-byte labels and one fixed-size key fit below Linux PIPE_BUF.
    # Close the writer before dispatch so a child reading to EOF can finish.
    read_fd, write_fd = os.pipe()
    with os.fdopen(read_fd, "rb") as reader:
        with os.fdopen(write_fd, "wb") as writer:
            writer.write(_document(scope))
        yield reader
