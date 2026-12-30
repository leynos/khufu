"""Define the non-sensitive identity of a mounted session credential."""

import dataclasses as dc
import enum
import re


@dc.dataclass(frozen=True, slots=True)
class Scope:
    """Bind the Secret to an authenticated cluster identity and namespace."""

    cluster: str
    namespace: str
    name: str

    def __post_init__(self) -> None:
        """Bound generated names before constructing input, for example web-1.

        Raises
        ------
        ValueError
            When the required identity is invalid.
        """
        label = r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?"
        if not self.cluster.strip() or not all(
            re.fullmatch(label, part) for part in (self.namespace, self.name)
        ):
            msg = "Invalid session Secret scope"
            raise ValueError(msg)


class Pending(enum.Enum):
    """Distinguish a missing outcome from no attempt."""

    CREATE = enum.auto()


@dc.dataclass(frozen=True, slots=True)
class Receipt:
    """Retain the server identity and resource version without key material."""

    scope: Scope
    uid: str
    version: str

    def __post_init__(self) -> None:
        """Reject incomplete evidence, for example an empty resource version.

        Raises
        ------
        ValueError
            When the required identity is invalid.
        """
        if not self.uid.strip() or not self.version.strip():
            msg = "Incomplete session Secret identity"
            raise ValueError(msg)


@dc.dataclass(frozen=True, slots=True)
class Seen:
    """Capture a fresh server identity and the expected key predicate."""

    receipt: Receipt
    has_key: bool


def _matches(live: Seen | None, expected: Receipt) -> bool:
    """Check the complete generation and mount predicate.

    Returns
    -------
    bool
        False, for example, if the named key is missing.
    """
    if live is None:
        return False
    return live.has_key is True and live.receipt == expected


def require_receipt(
    scope: Scope, expected: Pending | Receipt | None, live: Seen | None
) -> Receipt:
    """Compare inventory with a scoped observation.

    Returns
    -------
    Receipt
        Identity of the unchanged session credential.

    Raises
    ------
    ValueError
        For example, a changed resource version requires reconciliation.
    """
    msg = "Session Secret requires reconciliation"
    if not isinstance(expected, Receipt) or expected.scope != scope:
        raise ValueError(msg)
    if not _matches(live, expected):
        raise ValueError(msg)
    return expected
