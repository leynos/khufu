"""Decode closed, versioned host profile documents.

The file adapter uses this decoder for the ProfileStore port. Malformed or
ambiguous records raise UnsafeStorageError before any edit can replace them.
"""

import json
import typing as typ

from khufu.domain import profiles as model
from khufu.ports.profiles import UnsafeStorageError


def _unique(items: list[tuple[str, object]]) -> dict[str, object]:
    """Reject duplicate names before a decoder can silently discard values.

    Returns
    -------
    dict[str, object]
        A JSON object with unique keys.

    Raises
    ------
    UnsafeStorageError
        A key appeared twice.
    """
    result = dict(items)
    if len(result) != len(items):
        raise UnsafeStorageError
    return result


def _object(value: object) -> dict[str, object]:
    """Narrow a value from the JSON decoder, which guarantees string keys.

    Returns
    -------
    dict[str, object]
        A JSON object.

    Raises
    ------
    UnsafeStorageError
        A scalar or an array appeared in place of an object.
    """
    if not isinstance(value, dict):
        raise UnsafeStorageError
    return typ.cast("dict[str, object]", value)


def _records(doc: dict[str, object]) -> model.Records:
    """Validate the version and shape before decoding any settings.

    Returns
    -------
    model.Records
        Validated settings by profile name.

    Raises
    ------
    UnsafeStorageError
        The enclosing record or a profile has an unexpected shape.
    """
    if set(doc) != {"version", "profiles"}:
        raise UnsafeStorageError
    if type(doc["version"]) is not int or doc["version"] != 1:
        raise UnsafeStorageError
    return {
        model.profile_name(name): model.settings(_object(fields))
        for name, fields in _object(doc["profiles"]).items()
    }


def decode(raw: bytes) -> model.Records:
    """Parse only the versioned profile format.

    Returns
    -------
    model.Records
        Fully validated profile records.

    Raises
    ------
    UnsafeStorageError
        The document cannot safely be read or modified.
    """
    try:
        doc = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique)
        return _records(_object(doc))
    except ValueError, RecursionError:
        raise UnsafeStorageError from None
