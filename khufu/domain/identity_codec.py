"""Canonical public creation identities for comparison with authenticated views."""

import json
import re

from khufu.domain import bootstrap as b
from khufu.domain.environment import Creation
from khufu.domain.ledger import Digest

_OBJECTS = 4
_COMMAS = 15
_LIMIT = 16 * 1024
_CONFIGURATION = 8 * 1024
_LOCATION = 512
_DIGEST = re.compile(r"[0-9a-f]{64}")
_NAMESPACE = re.compile(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}")
_ENDPOINT = re.compile(r"https://127\.0\.0\.1:([1-9][0-9]{0,4})")
_MAX_PORT = 65535
_STRING = re.compile(rb'"(?:[^"\\]|\\.)*+"')


class InvalidIdentityError(ValueError):
    """The supplied value does not represent a canonical public identity."""


def _text(value: str, limit: int) -> str:
    """Bound ASCII before any pattern matching or nested parsing.

    Returns
    -------
    str
        The unchanged string, for example a canonical loopback URL.
    """
    _require(valid=type(value) is str)
    _require(valid=len(value) <= limit and value.isascii())
    return value


def _validate(identity: b.Identity) -> None:
    """Validate all scalar observations without inventing authenticated reads."""
    _require(valid=type(identity) is b.Identity)
    _require(valid=type(identity.request) is Creation)
    _require(valid=type(identity.backend) is b.Backend)
    _require(valid=type(identity.marker) is b.Marker)
    backend = identity.backend
    marker = identity.marker
    _require(valid=type(backend.uid) is int and backend.uid > 0)
    _require(valid=backend.local_rootless is True)
    _check_public_markers(identity)
    for digest in (
        backend.storage,
        backend.connection,
        identity.container,
        identity.image_id,
        marker.ca,
    ):
        _require(valid=_DIGEST.fullmatch(_text(digest, 64)) is not None)


def _require(*, valid: bool) -> None:
    """Refuse invalid values without reflecting any rejected input.

    Raises
    ------
    InvalidIdentityError
        If a record invariant does not hold.
    """
    if not valid:
        raise InvalidIdentityError


def _check_public_markers(identity: b.Identity) -> None:
    """Constrain marker, image and endpoint syntax.

    Raises
    ------
    InvalidIdentityError
        If any reference falls outside its canonical grammar.
    """
    marker = identity.marker
    _require(valid=_NAMESPACE.fullmatch(_text(marker.uid, 36)) is not None)
    if not re.fullmatch(r"sha256:[0-9a-f]{64}", _text(identity.manifest, 71)):
        raise InvalidIdentityError
    endpoint = _ENDPOINT.fullmatch(_text(identity.endpoint, _LOCATION))
    if endpoint is None or int(endpoint[1]) > _MAX_PORT:
        raise InvalidIdentityError


def _request(request: Creation) -> Creation:
    """Reconstruct the request before trusting its derived fingerprint.

    Returns
    -------
    Creation
        The validated candidate with normalized configuration.
    """
    return Creation(
        _text(request.environment_id, 49),
        _text(request.platform_digest, 64),
        _text(request.node, _LOCATION),
        _text(request.configuration, _CONFIGURATION),
    )


def encode(identity: b.Identity) -> bytes:
    """Encode exactly the fields of the typed identity and request fingerprint.

    Returns
    -------
    bytes
        Canonical ASCII JSON, for example encode(decode(record)) == record.

    Raises
    ------
    InvalidIdentityError
        For invalid observations or an unsupported request.
    """
    _validate(identity)
    try:
        request = _request(identity.request)
        backend = identity.backend
        fields = {
            "version": 1,
            "request": {
                "environment_id": request.environment_id,
                "platform_digest": request.platform_digest,
                "node": request.node,
                "configuration": request.configuration,
                "fingerprint": request.fingerprint,
            },
            "backend": {
                "uid": backend.uid,
                "storage": backend.storage,
                "connection": backend.connection,
                "local_rootless": backend.local_rootless,
            },
            "container": identity.container,
            "image_id": identity.image_id,
            "manifest": identity.manifest,
            "marker": {"ca": identity.marker.ca, "uid": identity.marker.uid},
            "endpoint": identity.endpoint,
        }
        raw = json.dumps(fields, sort_keys=True, separators=(",", ":")).encode("ascii")
        if len(raw) <= _LIMIT:
            return raw
    except TypeError, ValueError:
        pass
    raise InvalidIdentityError


def resource(identity: b.Identity) -> Digest:
    """Bind the inventory reference to every field of a confirmed identity.

    Returns
    -------
    Digest
        For example, replacing a marker changes the resource fingerprint.
    """
    return Digest.of(encode(identity))


def _bounded(raw: bytes) -> bool:
    """Bound containers before parsing. Configuration is a quoted scalar.

    Returns
    -------
    bool
        Whether a record can fit the four objects and sixteen leaves of v1.
    """
    if type(raw) is not bytes or len(raw) > _LIMIT:
        return False
    if not raw.isascii() or b"\0" in raw:
        return False
    structure = _STRING.sub(b"", raw)
    return (
        b"[" not in structure
        and structure.count(b"{") == _OBJECTS
        and structure.count(b",") == _COMMAS
    )


def decode(raw: bytes) -> b.Identity:
    """Rebuild the creation identity and compare the entire canonical record.

    Returns
    -------
    b.Identity
        The exact typed value, for example decode(encode(identity)) == identity.

    Raises
    ------
    InvalidIdentityError
        For malformed input or any discrepancy including fingerprint or version.
    """
    if _bounded(raw):
        try:
            fields = json.loads(raw)
            # Compare the entire re-encoding below, including both derived fields.
            fields.pop("version")
            request = fields["request"]
            request.pop("fingerprint")
            fields["request"] = Creation(**request)
            fields["backend"] = b.Backend(**fields["backend"])
            fields["marker"] = b.Marker(**fields["marker"])
            identity = b.Identity(**fields)
            if encode(identity) == raw:
                return identity
        except KeyError, TypeError, ValueError, AttributeError:
            pass
    raise InvalidIdentityError
