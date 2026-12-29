"""Model the test-only Episodic bootstrap until CNPG parity in task 3.3.2.

Only the test driver can supply observations or issue effects. The installed
application cannot import this fixture. A matching name is never a UID.
"""

import dataclasses as dc
import enum
import typing as typ
from http import HTTPStatus

if typ.TYPE_CHECKING:
    import collections.abc as cabc

HEAD = "20261123_000019"
REFERENCE = "episodic-local"
KEY = "database-url"


class State(enum.StrEnum):
    """Distinguish startup, operational failure and verified teardown."""

    ABSENT = "absent"
    STARTING = "starting"
    READY = "ready"
    FAILED = "failed"
    CLEANED = "cleaned"


@dc.dataclass(frozen=True, slots=True)
class Ownership:
    """Hold only independently observed identities, never credential material."""

    cluster: str
    namespace_uid: str
    owner: str
    service_uid: str
    workload_uid: str
    secret_uid: str

    def complete(self) -> bool:
        """Reject empty or reused object identifiers before claiming ownership.

        Returns
        -------
        bool
            Whether four distinct objects and a test identity are recorded.
        """
        objects = (
            self.namespace_uid,
            self.service_uid,
            self.workload_uid,
            self.secret_uid,
        )
        return bool(
            self.cluster
            and self.owner
            and all(objects)
            and len(set(objects)) == len(objects)
        )


@dc.dataclass(frozen=True, slots=True)
class Checks:
    """Separate PostgreSQL readiness, schema and application evidence."""

    service: bool
    pg_ready: bool
    binding_name: str
    key: str
    head: str
    http_status: int
    probes: tuple[tuple[str, str], ...]
    writable: bool

    def failure(self) -> str | None:
        """Reject the first missing receipt, including an empty HTTP probe list.

        Returns
        -------
        str | None
            A fixed label such as migration, or None for a usable fixture.
        """
        conditions = (
            (self.service, "service"),
            (self.pg_ready, "postgres"),
            ((self.binding_name, self.key) == (REFERENCE, KEY), "binding"),
            (self.head == HEAD, "migration"),
            (
                self.http_status == HTTPStatus.OK and ("database", "ok") in self.probes,
                "database",
            ),
            (all(status == "ok" for _, status in self.probes), "readiness"),
            (self.writable, "storage"),
        )
        return next((reason for passed, reason in conditions if not passed), None)


class Extraction:
    """Gate one operation and keep its failure independent from teardown."""

    def __init__(self) -> None:
        """Start without an ownership claim."""
        self.state = State.ABSENT
        self.primary: str | None = None
        self.cleanup: str | None = None
        self._owned: Ownership | None = None

    def start(self, receipt: Ownership) -> None:
        """Register a complete bootstrap receipt before waiting for readiness.

        Raises
        ------
        ValueError
            For example, an absent Service UID or a second registration.
        """
        fresh = self.state is State.ABSENT and self.cleanup is None
        if not fresh or not receipt.complete():
            msg = "Incomplete or repeated bootstrap"
            raise ValueError(msg)
        self._owned = receipt
        self.state = State.STARTING

    def exercise(
        self, current: Ownership, checks: Checks, operation: cabc.Callable[[], None]
    ) -> None:
        """Issue the profile/template operation only after all checks pass.

        Raises
        ------
        ValueError
            If the startup receipt is absent or has already been consumed.
        """
        if self.state is not State.STARTING or self.cleanup is not None:
            msg = "No pending bootstrap"
            raise ValueError(msg)
        self.primary = checks.failure() if current == self._owned else "ownership"
        if self.primary:
            self.state = State.FAILED
            return
        self.state = State.READY
        self.primary = "operation"
        try:
            operation()
            self.primary = "passed"
        finally:
            if self.primary != "passed":
                self.state = State.FAILED

    def close(
        self, current: Ownership, remove: cabc.Callable[[Ownership], bool]
    ) -> None:
        """Require current identities and confirmed absence before declaring cleanup.

        For example, interruption leaves cleanup pending for a fresh recheck.
        """
        if self.state is State.CLEANED:
            return
        if self._owned is None or current != self._owned:
            self.cleanup = "refused"
            return
        self.cleanup = "pending"
        if remove(self._owned):
            self.state = State.CLEANED
            self.cleanup = "removed"
