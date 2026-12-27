"""Share check validation between typed callers and contract decoding.

The pure rules here constrain identifiers and executor references irrespective
of which input adapter constructs the declaration. No wire types are needed.
"""

import dataclasses as dc
import enum
import re

APPLICATION = r"[a-z0-9][a-z0-9_-]*"
ENVIRONMENT = r"[A-Z_][A-Z0-9_]*"
IDENTIFIER = r"[a-z0-9][a-z0-9_-]{0,127}"
CATEGORIES = ("migrations", "fixtures", "functional")
CAP = 128
_MAX_PORT = 65535
_MAX_IMAGE = 716
_LABEL = r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?"
_REGISTRY = (
    rf"(?=[a-z0-9.-]{{1,253}}(?::|$)){_LABEL}(?:\.{_LABEL})*(?::([0-9]{{1,5}}))?"
)
_COMPONENT = r"[a-z0-9]+(?:(?:[._]|__|-+)[a-z0-9]+)*"
_PIN = (
    r"(?=[a-z0-9._/-]{1,255}[:@])"
    rf"{_COMPONENT}(?:/{_COMPONENT})*"
    r"(?::[a-zA-Z0-9_][a-zA-Z0-9_.-]{0,127})?@sha256:[0-9a-f]{64}"
)


def identifier(value: object) -> bool:
    """Recognize opaque IDs such as alembic-upgrade.

    Returns
    -------
    bool
        Whether the value is a bounded identifier.
    """
    return isinstance(value, str) and re.fullmatch(IDENTIFIER, value) is not None


def valid_pinned_image(image: object) -> bool:
    """Check a typed image value without reflecting it in diagnostics.

    Returns
    -------
    bool
        Whether it is a bounded, digest-pinned image reference.
    """
    if not isinstance(image, str) or len(image) > _MAX_IMAGE:
        return False
    reference = image
    if registry := re.match(r"(localhost|[^/]*[.:][^/]*)/", image):
        if not _valid_registry(registry[1]):
            return False
        reference = image[registry.end() :]
    return re.fullmatch(_PIN, reference) is not None


def _valid_registry(value: str) -> bool:
    """Check DNS labels and the optional port together.

    Returns
    -------
    bool
        True for localhost:5000, false for localhost:0.
    """
    match = re.fullmatch(_REGISTRY, value)
    if not match:
        return False
    port = match[1]
    return port is None or 1 <= int(port) <= _MAX_PORT


class Reason(enum.Enum):
    """Distinguish invalid inputs from a missing trusted assertion."""

    REVISION = enum.auto()
    CHECKS = enum.auto()
    APPROVAL = enum.auto()
    HOST_TRUST = enum.auto()


@dc.dataclass(frozen=True, slots=True)
class CheckRefusal:
    """Describe the rejected request without choosing a wire diagnostic."""

    reason: Reason
    identifier: str | None = None
