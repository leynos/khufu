"""Exercise bounded private journal selection with synthetic worker identities."""

import asyncio
import dataclasses as dc
import typing as typ
from unittest import mock

import cuprum
import pytest
from cmd_mox import CmdMox

from khufu.adapters.commands import creation_window as window
from khufu.adapters.commands.bounded import ByteSink
from tests.test_creation_origin import _EVENT, _EXPECTED, _line

if typ.TYPE_CHECKING:
    from cmd_mox import Invocation

_FIELDS = (
    "_UID,_EXE,_SYSTEMD_USER_UNIT,_SYSTEMD_INVOCATION_ID,"
    "PODMAN_EVENT,PODMAN_ID,PODMAN_TYPE,KHUFU_FENCE"
)
_BASE = (
    "--user",
    "--no-pager",
    "-q",
    "-n",
    "65",
    "-o",
    "json",
    "--output-fields=" + _FIELDS,
)
_INVOCATION = "_SYSTEMD_INVOCATION_ID=" + _EXPECTED.invocation


def _pair() -> window.Fences:
    """Generate an independent marker pair.

    Returns
    -------
    window.Fences
        Public process bindings only.
    """
    return window.Fences.fresh(_EXPECTED.uid, _EXPECTED.unit, _EXPECTED.invocation)


def _records(pair: window.Fences) -> list[dict[str, str]]:
    """Construct the observed seven-row form, with two post-fence events.

    Returns
    -------
    list
        The projections reported by both confirmed live probes.
    """
    rows = []
    for i, action in enumerate((
        pair.start,
        "create",
        "init",
        "start",
        pair.end,
        "died",
        "cleanup",
    )):
        row = dict(
            _EVENT,
            __CURSOR=f"s=opaque;i={i}",
            __SEQNUM=str(10 + i * 2),
            __MONOTONIC_TIMESTAMP=str(500 + i),
        )
        if action in {pair.start, pair.end}:
            row = {
                k: v
                for k, v in row.items()
                if not k.startswith("PODMAN_") and k != "_EXE"
            }
            row["KHUFU_FENCE"] = action
        else:
            row["PODMAN_EVENT"] = action
        rows.append(row)
    return rows


def test_inclusive_read() -> None:
    """Both calls filter by invocation alone, never the expected container."""
    pair = _pair()
    rows = _records(pair)
    calls = []

    def respond(call: Invocation) -> tuple[str, str, int]:
        """Simulate the two successive snapshots.

        Returns
        -------
        tuple
            One start record, then the whole stream.
        """
        calls.append(tuple(call.args))
        selected = rows[:1] if len(calls) == 1 else rows
        return b"".join(map(_line, selected)).decode(), "", 0

    with (
        CmdMox() as mox,
        mock.patch.object(asyncio, "timeout", wraps=asyncio.timeout) as limit,
    ):
        mox.mock("journalctl").runs(respond).times(2)
        mox.replay()
        start = asyncio.run(window.confirm(pair))
        assert start is not None, "Start fence not confirmed"
        assert asyncio.run(window.observed(start, _EXPECTED)), "Lost matching create"
    assert limit.call_args_list == [mock.call(5), mock.call(5)], "Wrong deadlines"
    assert calls == [
        (*_BASE, _INVOCATION),
        (*_BASE, "--cursor=s=opaque;i=0", _INVOCATION),
    ], "Selection drift"


def _sample() -> tuple[window.Anchor, list[dict[str, str]]]:
    """Bind the unmodified anchor before applying each fault.

    Returns
    -------
    tuple
        An immutable anchor and independent mutable journal rows.
    """
    pair = _pair()
    rows = _records(pair)
    return window.Anchor(pair, _line(rows[0])), rows


def _observe(anchor: window.Anchor, raw: bytes) -> bool:
    """Inject exactly one journal response after transport.

    Returns
    -------
    bool
        Whether a retained window matched.
    """
    with mock.patch.object(window, "_read", return_value=raw) as read:
        result = asyncio.run(window.observed(anchor, _EXPECTED))
        read.assert_awaited_once_with(_EXPECTED.invocation, "s=opaque;i=0")
        return result


@pytest.mark.parametrize(
    ("index", "field", "replacement"),
    [
        (0, "__CURSOR", "shifted"),
        (0, "PODMAN_EVENT", "create"),
        (1, "_EXE", "/foreign"),
        (1, "PODMAN_ID", "0" * 64),
        (1, "PODMAN_EVENT", "init"),
        (1, "KHUFU_FENCE", "mixed"),
        (2, "PODMAN_EVENT", "create"),
        (2, "PODMAN_TYPE", "image"),
        (3, "__CURSOR", "s=opaque;i=1"),
        (3, "__SEQNUM", "10"),
        (3, "__MONOTONIC_TIMESTAMP", "499"),
        (3, "__SEQNUM_ID", "f" * 32),
        (3, "_BOOT_ID", "f" * 32),
        (4, "_UID", "0"),
        (4, "_SYSTEMD_USER_UNIT", "foreign.service"),
        (4, "_SYSTEMD_INVOCATION_ID", "e" * 32),
        (4, "KHUFU_FENCE", "unexpected"),
        (5, "PODMAN_EVENT", "create"),
        (6, "PODMAN_EVENT", "unknown"),
        (6, "MESSAGE", "unexpected"),
    ],
)
def test_bad_row(index: int, field: str, replacement: str) -> None:
    """A changed projection cannot inherit a valid anchor."""
    anchor, rows = _sample()
    rows[index][field] = replacement
    assert not _observe(anchor, b"".join(map(_line, rows))), "Accepted corrupted window"


@pytest.mark.parametrize(
    "cut", ["start", "end", "newline", "duplicate", "reverse", "repeat", "foreign"]
)
def test_structure(cut: str) -> None:
    """Reject partial, reordered and structurally ambiguous replies."""
    anchor, rows = _sample()
    lines = list(map(_line, rows))
    raw = b"".join(lines)
    changed = {
        "start": raw[len(lines[0]) :],
        "end": raw.replace(lines[4], b""),
        "newline": raw[:-1],
        "duplicate": raw.replace(b'{"', b'{"_UID":"1","', 1),
        "reverse": b"".join(reversed(lines)),
        "repeat": raw
        + _line(
            dict(rows[4], __CURSOR="tail", __SEQNUM="30", __MONOTONIC_TIMESTAMP="600")
        ),
        "foreign": raw.replace(
            lines[2], _line(dict(rows[2], PODMAN_EVENT="create", PODMAN_ID="0" * 64))
        ),
    }
    assert not _observe(anchor, changed[cut]), "Ambiguous record accepted"


@pytest.mark.parametrize("count", [16, 64])
def test_limits(count: int) -> None:
    """Meet both limits exactly and then exceed them by one unit."""
    anchor, rows = _sample()
    while len(rows) < count:
        i = str(len(rows) + 1000)
        rows.append(dict(rows[-1], __SEQNUM=i, __MONOTONIC_TIMESTAMP=i, __CURSOR=i))
    size = 131072 // count
    lines = [_line(row).rstrip(b"\n").ljust(size - 1) + b"\n" for row in rows]
    raw = b"".join(lines)
    assert len(raw) == 131072, "Boundary missed"
    assert _observe(anchor, raw), "Exact boundary refused"
    assert not _observe(anchor, b" " + raw), "Byte overflow accepted"
    assert not _observe(
        anchor, b" " * 8192 + _line(rows[0]) + b"".join(map(_line, rows[1:]))
    ), "Long row accepted"
    extra = dict(
        rows[-1], __CURSOR="extra", __SEQNUM="2000", __MONOTONIC_TIMESTAMP="2000"
    )
    assert not _observe(anchor, b"".join(map(_line, rows + [extra] * (65 - count)))), (
        "Row overflow accepted"
    )


@pytest.mark.parametrize("fault", ["same", "variant", "root", "unit", "invocation"])
def test_no_query(fault: str) -> None:
    """Invalid markers and worker bindings cannot launch a child."""
    pair = _pair()
    cases = {
        "same": dc.replace(pair, end=pair.start),
        "variant": dc.replace(pair, start="0" * 32),
        "root": dc.replace(pair, uid=0),
        "unit": dc.replace(pair, unit="foreign"),
        "invocation": dc.replace(pair, invocation=""),
    }
    with mock.patch.object(cuprum.SafeCmd, "run") as run:
        assert asyncio.run(window.confirm(cases[fault])) is None, "Invalid marker"
        run.assert_not_called()


@pytest.mark.parametrize("fault", ["status", "stderr", "overflow", "partial"])
def test_transport(fault: str, capsys: pytest.CaptureFixture[str]) -> None:
    """Keep both streams private and reject uncertain results without retry."""
    pair = _pair()
    line = _line(_records(pair)[0]).decode()
    data = {
        "status": line,
        "stderr": line,
        "overflow": "é" * 70000,
        "partial": line[:-1],
    }
    out, err = ByteSink(131072), ByteSink(131072)
    with CmdMox() as mox:
        mox.mock("journalctl").with_args(*_BASE, _INVOCATION).returns(
            stdout=data[fault],
            stderr="private" if fault == "stderr" else "",
            exit_code=int(fault == "status"),
        )
        mox.replay()
        with mock.patch.object(window, "ByteSink", side_effect=[out, err]):
            assert asyncio.run(window.confirm(pair)) is None, (
                "Started after failed probe"
            )
    if fault == "overflow":
        assert out.tell() == 131073, "Unbounded or character-based capture"
    stdout, stderr = capsys.readouterr()
    assert not stdout + stderr, "Private journal echoed"


@pytest.mark.parametrize("failure", [TimeoutError, OSError])
def test_unavailable(failure: type[OSError]) -> None:
    """An unavailable service cannot yield a start observation."""
    with (
        mock.patch.object(cuprum.SafeCmd, "run", side_effect=failure) as run,
        mock.patch.object(asyncio, "timeout", wraps=asyncio.timeout) as limit,
    ):
        assert asyncio.run(window.confirm(_pair())) is None, "Unavailable service"
        limit.assert_called_once_with(5)
        run.assert_awaited_once_with(context=mock.ANY, capture=False, echo=True)


@pytest.mark.parametrize("fault", ["wrong", "mixed", "extra", "uid", "blank"])
def test_unconfirmed_start(fault: str) -> None:
    """A missing or untrusted start cannot supply an anchor."""
    pair = _pair()
    row = _records(pair)[0]
    cases = {
        "wrong": _line(dict(row, KHUFU_FENCE=pair.end)),
        "mixed": _line(dict(row, PODMAN_EVENT="create")),
        "extra": _line(row) * 2,
        "uid": _line(dict(row, _UID="0")),
        "blank": b"",
    }
    with mock.patch.object(window, "_read", return_value=cases[fault]) as read:
        assert asyncio.run(window.confirm(pair)) is None, "Unverified marker"
        read.assert_awaited_once_with(pair.invocation)


def test_refuse_substituted_anchor() -> None:
    """An anchor from another unit must not supply a cursor to the client."""
    anchor, _ = _sample()
    foreign = dc.replace(anchor, pair=dc.replace(anchor.pair, unit="other.service"))
    with mock.patch.object(window, "_read") as read:
        assert not asyncio.run(window.observed(foreign, _EXPECTED)), "Wrong unit"
        read.assert_not_called()
