"""Controlled manager probes and exact detached service construction."""

import annotationlib
import asyncio
import os
import secrets
import sys
import typing as typ
from pathlib import Path
from unittest import mock

import cuprum
import pytest
from cmd_mox import CmdMox

from khufu.adapters.commands import supervision as adapter
from khufu.domain import supervision as svc
from khufu.domain.ledger import Digest
from khufu.domain.submission import Manager
from khufu.domain.supervision import (
    Accepted,
    Attempt,
    Observation,
    Start,
    Stop,
    Worker,
)
from khufu.ports.supervision import Supervisor

if typ.TYPE_CHECKING:
    from cmd_mox import Invocation

_TASK = Attempt(Digest(b"ghillie"), 2)
_HOST = adapter.UserServices(Path("/private"))
_UNIT = f"khufu-job-{_TASK.job.value.hex()}-a2.service"
_RUNTIME = f"/run/user/{os.getuid()}"
_BUS = f"unix:path={_RUNTIME}/bus"


def test_reachable_degraded_manager(monkeypatch: pytest.MonkeyPatch) -> None:
    """A degraded local manager is reachable, unlike a missing session."""
    monkeypatch.setenv("XDG_RUNTIME_DIR", _RUNTIME)
    monkeypatch.delenv("SYSTEMD_BUS_ADDRESS", raising=False)
    monkeypatch.setenv("DBUS_SESSION_BUS_ADDRESS", _BUS)
    with CmdMox() as mox:
        mox.mock("systemctl").with_args("--user", "is-system-running").returns(
            stdout="degraded\n", exit_code=1
        )
        mox.replay()
        owner = Manager(_TASK.job, os.getuid())
        assert _HOST.probe(_TASK.job) == owner, "Wrong degraded state"
        monkeypatch.delenv("XDG_RUNTIME_DIR")
        assert _HOST.probe(_TASK.job) is None, "Missing session accepted"


def test_start(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Exercise exact argv including both env resets, isolation and finalization."""
    canary = secrets.token_hex(16)
    monkeypatch.setenv("KHUFU_CANARY", canary)
    log: list[tuple[str, ...]] = []

    def record(call: Invocation) -> tuple[str, str, int]:
        """Retain the complete invocation.

        Returns
        -------
        tuple[str,str,int]
            A successful noisy client.
        """
        log.append(tuple(call.args))
        import json

        return json.dumps({"unit": _UNIT, "invocation_id": "a" * 32}), canary, 0

    with CmdMox() as mox:
        mox.mock("systemd-run").runs(record)
        mox.replay()
        assert _HOST.start(_TASK) == Accepted("a" * 32), "Unexpected rejection"
    state = capsys.readouterr()
    assert canary not in state.out + state.err, "Leaked output"
    clean = ("/usr/bin/env", "-i", "INVOCATION_ID=${INVOCATION_ID}")
    python = (sys.executable, "-I", "-m", "khufu.worker")
    args = ("/private", _TASK.job.value.hex(), "2")
    post = (
        *clean,
        "SERVICE_RESULT=${SERVICE_RESULT}",
        "EXIT_STATUS=${EXIT_STATUS}",
        *python,
        "finalize",
        *args,
    )
    expected = [
        (
            "--user",
            "--service-type=exec",
            "--collect",
            "--json=short",
            f"--unit={_UNIT}",
            "--property=TimeoutStopSec=10s",
            "--property=ExecStopPost=" + " ".join(post),
            f"--setenv=XDG_RUNTIME_DIR={_RUNTIME}",
            f"--setenv=DBUS_SESSION_BUS_ADDRESS={_BUS}",
            "--expand-environment=yes",
            "--",
            *clean,
            "PATH=/usr/bin:/bin",
            "XDG_RUNTIME_DIR=${XDG_RUNTIME_DIR}",
            "DBUS_SESSION_BUS_ADDRESS=${DBUS_SESSION_BUS_ADDRESS}",
            *python,
            "run",
            *args,
        )
    ]
    assert log == expected, "Wrong service argv"
    forbidden = {"--scope", "--pty", "--pipe", "--wait"}
    assert forbidden.isdisjoint(log[0]), "Forbidden attachment"
    deadlines = (adapter.PROBE_SECONDS, adapter.START_SECONDS, adapter.INSPECT_SECONDS)
    assert deadlines == (5, 15, 5), "Deadline drift"


@pytest.mark.parametrize(
    ("error", "expected"),
    [
        ("Access denied", Start.DENIED),
        ("Disconnected", Start.MANAGER_EXIT),
        ("untrusted Access denied detail", Start.MANAGER_EXIT),
    ],
)
def test_start_failure(error: str, expected: Start) -> None:
    """Do not conflate lost replies with explicit rejection."""
    with CmdMox() as mox:
        mox.mock("systemd-run").returns(stderr=error, exit_code=1)
        mox.replay()
        assert _HOST.start(_TASK) is expected, "Wrong failure class"


def test_inspection() -> None:
    """Collect all four properties in one typed read."""
    with CmdMox() as mox:
        mox.mock("systemctl").with_args(
            "--user",
            "show",
            _UNIT,
            "--property=LoadState,ActiveState,Result,InvocationID",
        ).returns(
            stdout="ActiveState=inactive\nLoadState=not-found\nResult=success\nInvocationID=\n"
        )
        mox.replay()
        absent = Observation(
            svc.Load.ABSENT, svc.Activity.IDLE, svc.Outcome.SUCCESS, ""
        )
        assert _HOST.inspect(_TASK) == absent, "Incorrect manager read"


@pytest.mark.parametrize("output", ["", "LoadState=loaded\n" * 4, "x" * 1025])
def test_bad_properties(output: str) -> None:
    """Truncation or duplication cannot supply a missing identity."""
    with CmdMox() as mox:
        mox.mock("systemctl").returns(stdout=output)
        mox.replay()
        assert _HOST.inspect(_TASK) is None, "Incomplete properties accepted"


def test_invalid_path() -> None:
    """Reject systemd property expansion before any subprocess."""
    host = adapter.UserServices(Path("/private/%n"))
    assert host.start(_TASK) is Start.INVALID, "Accepted a unit specifier"


def test_deadline_and_cancellation(monkeypatch: pytest.MonkeyPatch) -> None:
    """A timeout is uncertain, cancellation propagates, and neither retries."""
    invoke = mock.AsyncMock(side_effect=[TimeoutError, asyncio.CancelledError])
    monkeypatch.setattr(cuprum.SafeCmd, "run", invoke)
    assert _HOST.start(_TASK) is Start.UNCERTAIN, "Client timeout inferred denial"
    invoke.assert_awaited_once_with(capture=True, echo=False)
    with pytest.raises(asyncio.CancelledError):
        _HOST.start(_TASK)
    assert invoke.await_count == 2, "Retried cancelled start"


@pytest.mark.parametrize(
    "output",
    [
        "{",
        "[]",
        "{}",
        "x" * 8192,
        '{"unit":"other","invocation_id":"' + "a" * 32 + '"}',
        '{"unit":"' + _UNIT + '","invocation_id":"bad"}',
        '{"unit":"'
        + _UNIT
        + '","unit":"'
        + _UNIT
        + '","invocation_id":"'
        + "a" * 32
        + '"}',
    ],
)
def test_untrusted_receipt(output: str) -> None:
    """Neither process success nor malformed receipts identify a service."""
    with CmdMox() as mox:
        mox.mock("systemd-run").returns(stdout=output, exit_code=0)
        mox.replay()
        assert _HOST.start(_TASK) is Start.INVALID_RECEIPT, "Invented a receipt"


def test_supervisor_capabilities() -> None:
    """Allow only manager observation and one bounded start by typed identity."""
    operations = typ.get_protocol_members(Supervisor)
    assert operations == {"probe", "start", "inspect"}, "Unexpected manager capability"
    inputs = typ.get_type_hints(
        adapter.UserServices,
        localns={"Path": Path},
        format=annotationlib.Format.FORWARDREF,
    )
    assert inputs == {"directory": Path}, "Unexpected manager input"


@pytest.mark.parametrize(
    ("record", "expected"),
    [
        (Accepted, {"invocation": str}),
        (Attempt, {"job": Digest, "number": int}),
        (
            Observation,
            {
                "load": svc.Load,
                "active": svc.Activity,
                "result": svc.Outcome,
                "invocation": str,
            },
        ),
        (Stop, {"result": str | None, "status": str | None, "event": str | None}),
        (
            Worker,
            {
                "attempt": Attempt,
                "invocation": str | None,
                "stop": Stop | None,
                "denied": bool,
            },
        ),
    ],
)
def test_service_record_types(record: type, expected: dict[str, object]) -> None:
    """Prevent conflating receipts, manager observations and durable stop fields."""
    observed = typ.get_type_hints(
        record, localns={"Digest": Digest}, format=annotationlib.Format.FORWARDREF
    )
    assert observed == expected, "Service identity contract changed"


def test_unusable_manager() -> None:
    """Remote bus overrides, transport failure and a stopping manager all fail."""
    session = {"XDG_RUNTIME_DIR": _RUNTIME}
    env = _TASK.job
    host = adapter.UserServices
    stopping = mock.Mock(exit_code=1, stdout="stopping")
    with (
        mock.patch.object(
            adapter, "_run", side_effect=[None, stopping, stopping]
        ) as run,
        mock.patch.dict(os.environ, session, clear=True),
    ):
        with mock.patch.dict(os.environ, SYSTEMD_BUS_ADDRESS="unix:path=/missing"):
            assert host.probe(env) is None, "Remote bus override accepted"
            run.assert_not_called()
        assert host.probe(env) is None, "Absent transport accepted"
        assert host.probe(env) is None, "Stopping manager accepted"
        assert host.inspect(Attempt(env)) is None, "Failed unit read accepted"


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("LoadState", "error"),
        ("LoadState", "not-found"),
        ("ActiveState", "activating"),
        ("ActiveState", ""),
        ("Result", "unknown"),
        ("Result", ""),
        ("InvocationID", "0" * 32),
        ("InvocationID", "a" * 31),
        ("InvocationID", "A" * 32),
    ],
)
def test_invalid_observation(field: str, value: str) -> None:
    """One malformed field prevents ownership even alongside valid evidence."""
    values = {
        "LoadState": "loaded",
        "ActiveState": "active",
        "Result": "success",
        "InvocationID": "b" * 32,
    }
    values[field] = value
    reply = "\n".join(f"{key}={item}" for key, item in values.items())
    assert adapter._parse(reply) is None, "Unrecognized property accepted"


@pytest.mark.parametrize("identity", ["0" * 32, "A" * 32, "b" * 31, ""])
def test_invalid_launch_identity(identity: str) -> None:
    """Even a correct unit name cannot rescue an invalid command receipt."""
    output = f'{{"unit":"{_UNIT}","invocation_id":"{identity}"}}'
    assert adapter._receipt(_TASK, output) is Start.UNCERTAIN, "Trusted bad receipt"


@pytest.mark.parametrize(
    ("result", "status", "retained"),
    [
        ("success", "0", ("success", "0")),
        ("exit-code", "255", ("exit-code", "255")),
        ("signal", "TERM", ("signal", "TERM")),
        ("success", "256", ("success", None)),
        ("success", "00", ("success", None)),
        ("signal", "BOGUS", ("signal", None)),
        ("invalid", "0", (None, "0")),
        (None, None, (None, None)),
    ],
)
def test_stop_boundary(
    result: str | None, status: str | None, retained: tuple[str | None, str | None]
) -> None:
    """Translate only known service status values while preserving event identity."""
    event = "b" * 32
    stop = adapter.service_stop(result, status, event)
    assert (stop.result, stop.status, stop.event) == (*retained, event), (
        "Wrong evidence"
    )


@pytest.mark.parametrize("identity", ["0" * 32, None, "A" * 32])
def test_unowned_stop(identity: str | None) -> None:
    """A collected unit cannot validate a stored receipt retroactively."""
    worker = Worker(_TASK, identity, Stop("success", "0", "b" * 32))
    missing = Observation(svc.Load.ABSENT, svc.Activity.IDLE, svc.Outcome.SUCCESS, "")
    assert worker.classify(missing) is svc.Verdict.UNKNOWN, "Unowned completion"
    assert not worker.confirmed_loss(missing), "Unowned absence"


def test_inactive_manager_service(monkeypatch: pytest.MonkeyPatch) -> None:
    """Confirm the exact user service through a read-only system query."""
    from khufu.domain.submission import Status

    uid = os.getuid()
    unit = f"user@{uid}.service"
    for key in (
        "XDG_RUNTIME_DIR",
        "DBUS_SESSION_BUS_ADDRESS",
        "SYSTEMD_BUS_ADDRESS",
        "DBUS_SYSTEM_BUS_ADDRESS",
    ):
        monkeypatch.delenv(key, raising=False)
    with CmdMox() as mox:
        mox.mock("systemctl").with_args(
            "--system",
            "show",
            unit,
            "--property=Id,LoadState,ActiveState,SubState,MainPID,Job,Result",
            "--all",
        ).returns(
            stdout=f"MainPID=0\nResult=success\nId={unit}\nLoadState=loaded\n"
            "ActiveState=inactive\nSubState=dead\nJob=\n"
        )
        mox.replay()
        with mock.patch.object(adapter.os, "lstat", side_effect=FileNotFoundError):
            session = _HOST.session(_TASK.job)
        assert session.status is Status.ABSENT, "Lost corroborated absence"
