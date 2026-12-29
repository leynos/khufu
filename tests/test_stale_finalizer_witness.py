"""Challenge the installed finalizer witness at its command and evidence edges."""

import json
import sys
import types
import typing as typ
from unittest import mock

import pytest
from cmd_mox import CmdMox

from khufu.adapters.commands import supervision as adapter
from khufu.domain.supervision import Worker
from tests import test_supervision_wheel as witness
from tests.test_worker_entry import reserve

if typ.TYPE_CHECKING:
    from pathlib import Path

_CANARY = "1" * 32
_ABSENT = "LoadState=not-found\nActiveState=inactive\nResult=success\nInvocationID=\n"
_FIELDS = {
    "operation": "finalize",
    "state": "rejected",
    "attempt": 2,
    "reason": "FINALIZER_STALE",
}
_EVENT = json.dumps({"message": "supervision", "fields": _FIELDS})


@pytest.fixture
def receipt(tmp_path: Path) -> Worker:
    """Persist the original worker independently of the attempt under test.

    Returns
    -------
    Worker
        The first attempt that must remain unchanged.
    """
    identity = "c" * 32
    return Worker(reserve(tmp_path, identity), identity)


def test_controlled_witness(tmp_path: Path, receipt: Worker) -> None:
    """Require the witness to dispatch the isolated module and check collection."""
    job = receipt.attempt.job.value.hex()
    unit = f"khufu-job-{job}-a2.service"
    query = (
        "--user",
        "show",
        unit,
        "--property=LoadState,ActiveState,Result,InvocationID",
    )
    with (
        mock.patch.object(witness.khufu, "__file__", sys.executable),
        mock.patch.object(witness, "_delegation"),
        mock.patch.object(witness, "_exercise", return_value=receipt),
        mock.patch.object(witness, "secrets", token_hex=lambda _size: _CANARY),
        CmdMox() as mox,
    ):
        mox.mock("systemctl").with_args(*query).returns(stdout=_ABSENT).times(2)
        mox.mock("systemd-run").with_args(
            "--user",
            "--collect",
            "--wait",
            "--pipe",
            "--quiet",
            f"--unit={unit}",
            "--property=RuntimeMaxSec=10s",
            "--expand-environment=yes",
            "--",
            "/usr/bin/env",
            "-i",
            "INVOCATION_ID=${INVOCATION_ID}",
            f"SERVICE_RESULT={_CANARY}",
            "EXIT_STATUS=0",
            sys.executable,
            "-I",
            "-m",
            "khufu.worker",
            "finalize",
            str(tmp_path),
            job,
            "2",
        ).returns(stderr="private " + _EVENT, exit_code=7)
        mox.replay()
        witness.witness(tmp_path)


@pytest.mark.parametrize(
    ("change", "failure"),
    [
        ({"exit_code": 0}, "exit changed"),
        ({"stdout": _EVENT}, "machine output"),
        ({"stderr": _CANARY + _EVENT}, "Environment leak"),
        ({"stderr": ""}, "No private stale diagnostic"),
        ({"stderr": _EVENT.replace("rejected", "accepted")}, "Unsafe event"),
    ],
)
def test_invalid_evidence(
    tmp_path: Path, receipt: Worker, change: dict[str, object], failure: str
) -> None:
    """A zero exit, wrong stream, leaked canary or incorrect event must fail."""
    response = types.SimpleNamespace(
        **({"exit_code": 7, "stdout": "", "stderr": _EVENT} | change)
    )
    with (
        mock.patch.object(witness, "secrets", token_hex=lambda _size: _CANARY),
        mock.patch.object(
            adapter.UserServices, "inspect", return_value=adapter._parse(_ABSENT)
        ),
        mock.patch.object(adapter, "_run", return_value=response) as run,
        pytest.raises(AssertionError, match=failure),
    ):
        witness._stale_finalizer(adapter.UserServices(tmp_path), receipt)
    run.assert_awaited_once()


def test_occupied_service(tmp_path: Path, receipt: Worker) -> None:
    """Refuse an occupied unit before constructing a command."""
    host = adapter.UserServices(tmp_path)
    occupied = adapter._parse(_ABSENT.replace("not-found", "loaded"))
    with (
        mock.patch.object(adapter.UserServices, "inspect", return_value=occupied),
        mock.patch.object(adapter, "_systemd_run") as build,
        pytest.raises(AssertionError, match="Test unit unavailable"),
    ):
        witness._stale_finalizer(host, receipt)
    build.assert_not_called()
