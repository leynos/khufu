"""Encode local image references and version 6 argument evidence.

Share the same derivation between build preparation and receipt validation.
Persist a digest so replay can check the declaration without storing argv.
"""

import json
import typing as typ

from khufu.domain.ledger import Digest

if typ.TYPE_CHECKING:
    from khufu.domain.images import Inputs


def local_tag(nonce: str) -> str:
    """Format the local build reference without registry resolution.

    Returns
    -------
    str
        Exact name used for dispatch, independent inspection and recovery.
    """
    return f"localhost/khufu/build:{nonce}"


def argument_digest(inputs: Inputs) -> Digest:
    """Bind the public build options to their version 6 representation.

    Returns
    -------
    Digest
        Hash of sorted pairs, for example an empty list for no arguments.
    """
    options = json.dumps(sorted(inputs.arguments), separators=(",", ":"))
    return Digest.of(options.encode())
