"""Recognize complete canonical version-one plans on ledger retrieval."""

import json
import re

from khufu.domain.checks import valid_source_revision
from khufu.domain.jobs import Effect
from khufu.domain.plans import Binding, valid_binding, valid_version

_PIN = re.compile(r"[0-9a-f]{64}")
_ID = re.compile(r"[a-z0-9][a-z0-9_-]*")
_IMAGE = re.compile(r"sha256:[0-9a-f]{64}")
_NAMES = (
    "schema_version application revision contract settings suite image chart "
    "overlays bindings compatibility checks effects"
)
_FIELDS = frozenset(_NAMES.split())


def _image(item: dict) -> bool:
    """Return whether all six public image commitments are present and typed.

    Returns
    -------
    bool
        True for valid version-one fields.
    """
    pins = {"fingerprint", "arguments", "recipe"}
    return all((
        item.keys() == pins | {"identity", "manifest", "platform"},
        all(_PIN.fullmatch(item[k]) for k in pins),
        _IMAGE.fullmatch(item["identity"]),
        _IMAGE.fullmatch(item["manifest"]),
        re.fullmatch(r"linux/[a-z0-9_]+(?:/v[0-9]+)?", item["platform"]),
    ))


def _compatible(item: dict) -> bool:
    """Validate locked node membership for each named closed range.

    Returns
    -------
    bool
        True for valid version-one fields.
    """
    ranges = item["ranges"]
    node = item["node"]
    if item.keys() != {"lock", "node", "ranges"} or not _PIN.fullmatch(item["lock"]):
        return False
    if not valid_version(node, encoded=True) or "chart" not in ranges:
        return False
    for name, pair in ranges.items():
        if not isinstance(pair, list):
            return False
        low, high = pair
        if not all((
            _ID.fullmatch(name),
            valid_version(low, encoded=True),
            valid_version(high, encoded=True),
            low <= node <= high,
        )):
            return False
    return True


def _check(item: dict) -> bool:
    """Recognize host authorization and reject unexpected fields.

    Returns
    -------
    bool
        True for valid version-one fields.
    """
    auth = item["authorization"]
    return all((
        item.keys() == {"id", "declaration", "executor", "authorization"},
        _ID.fullmatch(item["id"]),
        _PIN.fullmatch(item["declaration"]),
        (item["executor"] == "job" and auth is None)
        or (item["executor"] == "host" and _PIN.fullmatch(auth)),
    ))


def _projection(doc: dict) -> bool:
    """Require every list and reject unknown keys, even inside empty sections.

    Returns
    -------
    bool
        True for valid version-one fields.
    """
    lists = ("overlays", "bindings", "checks", "effects")
    if not all(isinstance(doc[k], list) for k in lists):
        return False
    checks = doc["checks"]
    return all((
        doc.keys() == _FIELDS,
        type(doc["schema_version"]) is int,
        doc["schema_version"] == 1,
        _ID.fullmatch(doc["application"]),
        valid_source_revision(doc["revision"]),
        doc["suite"] in {"contract", "smoke", "integration"},
        all(_PIN.fullmatch(doc[k]) for k in ("contract", "settings", "chart")),
        all(map(_PIN.fullmatch, doc["overlays"])),
        _image(doc["image"]),
        _compatible(doc["compatibility"]),
        all("key" in b and valid_binding(Binding(**b)) for b in doc["bindings"]),
        all(map(_check, checks)),
        len({c["id"] for c in checks}) == len(checks),
        all(name in Effect.__members__ for name in doc["effects"]),
    ))


def canonical_plan(data: bytes) -> bool:
    """Recognize the canonical bytes of a bounded ledger projection.

    Returns
    -------
    bool
        False for malformed JSON, unrecognized fields or alternate encodings.
    """
    try:
        doc = json.loads(data)
        return (
            _projection(doc)
            and json.dumps(doc, sort_keys=True, separators=(",", ":")).encode() == data
        )
    except AttributeError, KeyError, TypeError, ValueError, RecursionError:
        return False
