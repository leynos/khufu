"""Scoped submission identities and decisions, independent of persistence.

khufu.application.submission applies these decisions within a writer
transaction. Refusals describe the outcome without choosing a transport.
"""

import dataclasses as dc
import enum
import re
import typing as typ

from khufu.domain.ledger import Digest

if typ.TYPE_CHECKING:
    from khufu.domain.ledger import Job, Plan


@dc.dataclass(frozen=True, slots=True)
class Manager:
    """Verified execution environment and owning systemd user identity."""

    environment: Digest
    uid: int

    def __post_init__(self) -> None:
        """Reject invalid or privileged identities before matching.

        Raises
        ------
        ValueError
            For an invalid user identity.
        """
        if type(self.uid) is not int or self.uid <= 0:
            message = "invalid user manager"
            raise ValueError(message)


@dc.dataclass(frozen=True, slots=True)
class Request:
    """A trusted descriptor path, hashed caller key and frozen plan."""

    plan: Plan
    operation: tuple[str, ...]
    key: Digest

    @property
    def scope(self) -> Digest:
        """Hash the canonical operation path, for example run.create.

        Returns
        -------
        Digest
            Stable operation identity independent of application or plan.

        Raises
        ------
        ValueError
            For a malformed internal operation path.
        """
        if len(self.operation) != _PATH_LENGTH or any(
            not re.fullmatch(r"[a-z]+(?:-[a-z]+)*", word) for word in self.operation
        ):
            message = "invalid operation path"
            raise ValueError(message)
        return Digest.of(".".join(self.operation).encode())


_PATH_LENGTH = 2


class Refusal(enum.Enum):
    """Reasons a submission did not return a committed job."""

    USER_MANAGER_UNAVAILABLE = enum.auto()
    PLAN_NOT_FOUND = enum.auto()
    IDEMPOTENCY_CONFLICT = enum.auto()
    LEDGER_BUSY = enum.auto()
    LEDGER_INTEGRITY = enum.auto()
    LEDGER_FAILURE = enum.auto()
    LEDGER_BROKEN_REFERENCE = enum.auto()


class Decision(enum.Enum):
    """The three possible scoped key decisions."""

    CREATE = enum.auto()
    REPLAY = enum.auto()
    CONFLICT = enum.auto()


@dc.dataclass(frozen=True, slots=True)
class Receipt:
    """Committed identity and whether this transaction created it."""

    job: Job
    created: bool


def decide(request: Request, existing: Plan | None) -> Decision:
    """Compare the referenced plan, for example decide(request, None).

    Returns
    -------
    Decision
        Creation, replay or conflict independently of worker state.
    """
    if existing is None:
        return Decision.CREATE
    return Decision.REPLAY if request.plan == existing else Decision.CONFLICT


class Mode(enum.IntEnum):
    """Stable storage codes shared by submission and reporting."""

    SUPERVISED = 1
    FOREGROUND = 2


class Status(enum.Enum):
    """Local session evidence before any attempt to start a service."""

    REACHABLE = enum.auto()
    ABSENT = enum.auto()
    UNKNOWN = enum.auto()
    UNSAFE = enum.auto()


@dc.dataclass(frozen=True, slots=True)
class Session:
    """Observed local identity, including hosts without a user manager."""

    environment: Digest
    uid: int
    status: Status

    def select(self, expected: Manager, request: Request) -> Mode | None:
        """Choose ownership, for example session.select(owner, request).

        Returns
        -------
        Mode | None
            Eligible execution policy or no safe selection.
        """
        if self.uid != expected.uid or self.environment != expected.environment:
            return None
        if request.plan.environment != self.environment:
            return None
        if self.status is Status.REACHABLE:
            return Mode.SUPERVISED
        if self.status is Status.ABSENT:
            return Mode.FOREGROUND
        return None
