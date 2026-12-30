"""Read a private, bounded journal window without authorizing any action."""

import asyncio
import dataclasses as dc
import io
import typing as typ
import uuid

import cuprum

from khufu.adapters import creation_origin as origin
from khufu.adapters import journal_projection as journal
from khufu.adapters.commands import _journalctl
from khufu.domain import bootstrap

if typ.TYPE_CHECKING:
    import collections.abc as cabc

    from khufu.domain.supervision import Worker

_BYTES = 128 * 1024
_ROWS = 64
_FIELDS = (
    "_UID,_EXE,_SYSTEMD_USER_UNIT,_SYSTEMD_INVOCATION_ID,"
    "PODMAN_EVENT,PODMAN_ID,PODMAN_TYPE,KHUFU_FENCE"
)
_PROCESS = journal.METADATA | {"_UID", "_SYSTEMD_USER_UNIT", "_SYSTEMD_INVOCATION_ID"}
_EVENT = _PROCESS | {"_EXE", "PODMAN_ID", "PODMAN_TYPE", "PODMAN_EVENT"}
_ACTIONS = {"create", "init", "start", "died", "cleanup"}


@dc.dataclass(frozen=True, slots=True)
class Fences:
    """Fresh, independent markers for one known supervised invocation."""

    uid: int
    unit: str
    invocation: str
    start: str
    end: str

    @classmethod
    def fresh(cls, uid: int, unit: str, invocation: str) -> Fences:
        """Generate the markers before any worker effect.

        Returns
        -------
        Fences
            One pair for a single attempted creation.
        """
        return cls(uid, unit, invocation, str(uuid.uuid4()), str(uuid.uuid4()))

    def valid(self) -> bool:
        """Reject ambiguous pairs before even consulting the journal.

        Returns
        -------
        bool
            Whether this worker and both random markers have canonical forms.
        """
        if not origin.valid_worker(self.uid, self.unit, self.invocation):
            return False
        return self.start != self.end and all(map(_marker, (self.start, self.end)))


def _marker(value: str) -> bool:
    """Recognize canonical random UUIDs.

    Returns
    -------
    bool
        A lower-case, hyphenated version-four UUID is required.
    """
    if type(value) is not str:
        return False
    try:
        return str(uuid.UUID(value, version=4)) == value
    except ValueError:
        return False


@dc.dataclass(frozen=True, slots=True)
class Anchor:
    """Private pre-effect observation, including its exact first cursor."""

    pair: Fences
    record: bytes = dc.field(repr=False)


class ByteSink(io.StringIO):
    """Retain at most one byte beyond the limit while draining the child."""

    def __init__(self, limit: int = _BYTES) -> None:
        """For example, ByteSink(16) retains up to 17 bytes."""
        super().__init__()
        self.limit = limit

    def write(self, text: str, /) -> int:
        """Count bytes via Cuprum's lossless Latin-1 transport.

        Returns
        -------
        int
            Full consumed length even if overflow discarded the suffix.
        """
        available = self.limit + 1 - self.tell()
        if available:
            super().write(text[:available])
        return len(text)


_Sink = ByteSink


async def run_bounded(
    command: cuprum.SafeCmd,
    out: ByteSink,
    err: ByteSink,
    deadline: asyncio.Timeout,
) -> int:
    """Drain a child into separate bounded sinks under the caller's deadline.

    Returns
    -------
    int
        Exit status only. For example, a zero status still requires the
        caller to check stderr and the retained byte count.
    """
    context = cuprum.ExecutionContext(
        stdout_sink=out, stderr_sink=err, encoding="latin-1", cancel_grace=0
    )
    async with deadline:
        result = await command.run(context=context, capture=False, echo=True)
    return result.exit_code


async def _read(invocation: str, cursor: str | None = None) -> bytes:
    """Read inclusively, retaining an extra row to reveal truncation.

    Returns
    -------
    bytes
        Empty for any uncertain transport outcome.
    """
    command = _journalctl(
        "--user",
        "--no-pager",
        "-q",
        "-n",
        str(_ROWS + 1),
        "-o",
        "json",
        "--output-fields=" + _FIELDS,
        *((f"--cursor={cursor}",) if cursor else ()),
        "_SYSTEMD_INVOCATION_ID=" + invocation,
    )
    out, err = _Sink(), _Sink()
    try:
        status = await run_bounded(command, out, err, asyncio.timeout(5))
    except OSError, TimeoutError:
        return b""
    if any((status, err.tell(), out.tell() > _BYTES)):
        return b""
    return out.getvalue().encode("latin-1")


def _worker(row: dict[str, str], pair: Fences) -> bool:
    """Require the same trusted process bindings throughout the selection.

    Returns
    -------
    bool
        True only for the recorded worker, without trusting marker text.
    """
    return all((
        row.get("_UID") == str(pair.uid),
        row.get("_SYSTEMD_USER_UNIT") == pair.unit,
        row.get("_SYSTEMD_INVOCATION_ID") == pair.invocation,
    ))


def _fence(row: dict[str, str], marker: str) -> bool:
    """Allow markers with or without a trusted executable field.

    Returns
    -------
    bool
        Whether the row contains exactly one marker and no event fields.
    """
    return (
        row.keys() - {"_EXE"} == _PROCESS | {"KHUFU_FENCE"}
        and row.get("KHUFU_FENCE") == marker
    )


async def confirm(pair: Fences) -> Anchor | None:
    """Confirm a single fresh start marker before the worker may proceed.

    Returns
    -------
    Anchor | None
        None if the worker cannot pin the start of this observation.
    """
    if not pair.valid():
        return None
    raw = await _read(pair.invocation)
    row = journal.projection(raw)
    if not row or not _worker(row, pair):
        return None
    return Anchor(pair, raw) if _fence(row, pair.start) else None


def _rows(raw: bytes) -> list[bytes]:
    """Enforce transport and record bounds before decoding any JSON.

    Returns
    -------
    list[bytes]
        Complete newline-terminated records, or no usable evidence.
    """
    if len(raw) > _BYTES or not raw.endswith(b"\n"):
        return []
    if raw.count(b"\n") > _ROWS:
        return []
    rows = [line + b"\n" for line in raw[:-1].split(b"\n")]
    return rows if all(len(row) <= journal.RECORD_LIMIT for row in rows) else []


@dc.dataclass(slots=True)
class _Window:
    """Accumulate one bounded observation in journal order."""

    cursors: set[str] = dc.field(default_factory=set)
    sequence: int = -1
    clock: int = -1
    created: bool = False
    closed: bool = False

    def advance(self, row: dict[str, str], start: dict[str, str]) -> bool:
        """Require one boot and increasing sequence, allowing unrelated gaps.

        Returns
        -------
        bool
            False on duplicate cursors or reversed observations.
        """
        seq, tick = int(row["__SEQNUM"]), int(row["__MONOTONIC_TIMESTAMP"])
        if not all((
            row["_BOOT_ID"] == start["_BOOT_ID"],
            row["__SEQNUM_ID"] == start["__SEQNUM_ID"],
            row["__CURSOR"] not in self.cursors,
            seq > self.sequence,
            tick >= self.clock,
        )):
            return False
        self.sequence, self.clock = seq, tick
        self.cursors.add(row["__CURSOR"])
        return True

    def accept(
        self, row: dict[str, str], line: bytes, expected: origin.Expected, end: str
    ) -> bool:
        """Distinguish the end marker from Podman activity.

        Returns
        -------
        bool
            Whether the observation is valid at this position.
        """
        if not _fence(row, end):
            return self.event(row, line, expected)
        if self.closed or not self.created:
            return False
        self.closed = True
        return True

    def event(
        self, row: dict[str, str], line: bytes, expected: origin.Expected
    ) -> bool:
        """Refuse extra creates anywhere, even after the closing marker.

        Returns
        -------
        bool
            Whether this event is consistent with the single inspected node.
        """
        if row.keys() != _EVENT or row["PODMAN_TYPE"] != "container":
            return False
        if row["PODMAN_EVENT"] == "create":
            if self.created or self.closed:
                return False
            self.created = origin.matches_create(line, expected, complete=True)
            return self.created
        return all((
            self.created,
            row["PODMAN_EVENT"] in _ACTIONS,
            row["PODMAN_ID"] == expected.container,
            row["_EXE"] == expected.executable,
        ))


async def observed(anchor: Anchor, expected: origin.Expected) -> bool:
    """Inspect retained evidence after child exit and the end marker.

    Returns
    -------
    bool
        An exact observed creation, never a delivery or ownership guarantee.
    """
    pair = anchor.pair
    start = journal.projection(anchor.record)
    if not start or not pair.valid():
        return False
    if not _worker(start, pair) or not _fence(start, pair.start):
        return False
    raw = await _read(pair.invocation, start["__CURSOR"])
    return _retained(_rows(raw), start, pair, expected)


def _retained(
    lines: list[bytes], start: dict[str, str], pair: Fences, expected: origin.Expected
) -> bool:
    """Check all records, including the tail after the end marker.

    Returns
    -------
    bool
        True only if the initial observation reappears unchanged.
    """
    if not lines or journal.projection(lines[0]) != start:
        return False
    window = _Window()
    window.advance(start, start)
    for line in lines[1:]:
        row = journal.projection(line)
        if not row or not _worker(row, pair):
            return False
        if not window.advance(row, start):
            return False
        if not window.accept(row, line, expected, pair.end):
            return False
    return window.closed


@dc.dataclass(frozen=True, slots=True)
class Evidence:
    """An anchored journal window and the trusted independent inspection source."""

    anchor: Anchor
    executable: str
    before: bootstrap.Origin
    inspect: cabc.Callable[[], cabc.Awaitable[bootstrap.Observation]]

    async def observe(
        self, owner: Worker
    ) -> tuple[bootstrap.Origin, bootstrap.Observation, bootstrap.Observation]:
        """Require complete attribution before inspecting the target twice.

        Returns
        -------
        tuple
            The prior origin and two separately authenticated views.

        Raises
        ------
        TargetMismatchError
            On missing invocation or uncertain journal evidence.
        """
        expected = origin.Expected(
            self.before.backend.uid,
            owner.attempt.unit,
            owner.invocation or "",
            self.executable,
            self.before.created_container,
        )
        if not await observed(self.anchor, expected):
            raise bootstrap.TargetMismatchError
        return self.before, await self.inspect(), await self.inspect()
