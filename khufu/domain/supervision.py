"""Pure identities and conservative observations for ADR 0003."""

import dataclasses as dc
import enum
import re
import typing as typ

if typ.TYPE_CHECKING:
    from khufu.domain.ledger import Digest

_MAX_ATTEMPT = 9999


class Load(enum.StrEnum):
    """Distinguish a known unit from a confirmed absence."""

    PRESENT = "loaded"
    ABSENT = "not-found"


class Activity(enum.StrEnum):
    """Only running or settled units have actionable evidence."""

    RUNNING = "active"
    IDLE = "inactive"
    FAILED = "failed"


class Outcome(enum.StrEnum):
    """Closed outcome vocabulary retaining the original ledger spelling."""

    SUCCESS = "success"
    PROTOCOL = "protocol"
    TIMEOUT = "timeout"
    EXIT_CODE = "exit-code"
    SIGNAL = "signal"
    CORE_DUMP = "core-dump"
    WATCHDOG = "watchdog"
    START_LIMIT = "start-limit-hit"
    RESOURCES = "resources"
    MEMORY = "oom-kill"
    CONDITION = "exec-condition"


_RESULTS = frozenset(item.value for item in Outcome)


class Start(enum.Enum):
    """Transport outcome, distinct from worker ownership."""

    INVALID = "LOCAL_ARGUMENT"
    DENIED = "ACCESS_DENIED"
    UNCERTAIN = "NO_REPLY"
    MANAGER_EXIT = "MANAGER_EXIT"
    INVALID_RECEIPT = "INVALID_RECEIPT"


@dc.dataclass(frozen=True, slots=True)
class Accepted:
    """An independent systemd-run receipt for the requested unit."""

    invocation: str


class Verdict(enum.IntEnum):
    """Recovery classifications with distinct identities."""

    LIVE = 0
    COMPLETE = 1
    DENIED = 7
    UNKNOWN = 10
    ORPHAN = 11
    STOPPED = 12


@dc.dataclass(frozen=True, slots=True)
class Attempt:
    """The full digest fits the ADR job component without a display prefix."""

    job: Digest
    number: int = 1

    def __post_init__(self) -> None:
        """Reject attempts outside the ADR numbering range.

        Raises
        ------
        ValueError
            For an invalid service suffix.
        """
        if type(self.number) is not int or not 1 <= self.number <= _MAX_ATTEMPT:
            message = "invalid worker attempt"
            raise ValueError(message)


@dc.dataclass(frozen=True, slots=True)
class Stop:
    """Only allow bounded systemd classifications to cross into storage."""

    result: str | None
    status: str | None
    event: str | None = None

    def __post_init__(self) -> None:
        """Discard absent or unrecognized environment values."""
        if self.result not in _RESULTS:
            object.__setattr__(self, "result", None)
        if not re.fullmatch(r"[0-9]{1,3}|[A-Z]{2,8}", self.status or ""):
            object.__setattr__(self, "status", None)


@dc.dataclass(frozen=True, slots=True)
class Observation:
    """One manager read, with no authority derived from a name alone."""

    load: Load
    active: Activity
    result: Outcome
    invocation: str

    @property
    def running(self) -> bool:
        """Check the activity and manager outcome together.

        Returns
        -------
        bool
            True only for healthy running activity, independent of ownership.
        """
        return (self.active, self.result) == (Activity.RUNNING, Outcome.SUCCESS)

    def matches(self, identity: str | None) -> bool:
        """Check both sources, for example seen.matches(worker.invocation).

        Returns
        -------
        bool
            Whether this observation identifies an owned invocation.
        """
        return (
            self.load is Load.PRESENT
            and self.invocation == identity
            and valid_invocation(self.invocation)
        )


@dc.dataclass(frozen=True, slots=True)
class Worker:
    """Committed intent, optional verified invocation and one stop event."""

    attempt: Attempt
    invocation: str | None = None
    stop: Stop | None = None
    denied: bool = False

    def classify(self, seen: Observation | None) -> Verdict:
        """Reconcile a read, for example worker.classify(seen).

        Returns
        -------
        Verdict
            A service result, never an application success claim.
        """
        if seen is None:
            return Verdict.UNKNOWN
        if seen.load is not Load.ABSENT:
            if not seen.matches(self.invocation):
                return Verdict.ORPHAN
            if seen.running and not self.stop:
                return Verdict.LIVE
        return self._outcome()

    def confirmed_loss(self, seen: Observation | None) -> bool:
        """Check loss evidence, for example worker.confirmed_loss(seen).

        Returns
        -------
        bool
            True for confirmed absence after denial or verified worker loss.
        """
        if seen is None:
            return False
        if seen.load is Load.ABSENT:
            return self.denied or valid_invocation(self.invocation)
        if not seen.matches(self.invocation):
            return False
        return self.stop is not None or seen.active in {Activity.IDLE, Activity.FAILED}

    def _outcome(self) -> Verdict:
        """Read terminal evidence independently of manager collection.

        Returns
        -------
        Verdict
            Only an explicit success with zero status qualifies.
        """
        if self.denied:
            return Verdict.DENIED
        if not valid_invocation(self.invocation):
            return Verdict.UNKNOWN
        if self.stop is None or None in {self.stop.result, self.stop.status}:
            return Verdict.UNKNOWN
        return (
            Verdict.COMPLETE
            if (self.stop.result, self.stop.status) == (Outcome.SUCCESS, "0")
            else Verdict.STOPPED
        )


@dc.dataclass(frozen=True, slots=True)
class Invocation:
    """A validated non-null service identity independent of its source."""

    value: str

    def __post_init__(self) -> None:
        """Reject placeholders and noncanonical identity encodings.

        Raises
        ------
        ValueError
            The identity cannot authenticate a service.
        """
        if self.value == "0" * 32 or not re.fullmatch(r"[0-9a-f]{32}", self.value):
            message = "invalid service identity"
            raise ValueError(message)


def valid_invocation(identity: object) -> typ.TypeGuard[str]:
    """Validate a manager identity, for example valid_invocation("0"*32) is false.

    Returns
    -------
    typ.TypeGuard[str]
        Whether a non-zero systemd identity is present.
    """
    if not isinstance(identity, str):
        return False
    try:
        Invocation(identity)
    except ValueError:
        return False
    return True
