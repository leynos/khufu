"""Verify that the service launcher satisfies the creation worker policy."""

import dataclasses as dc
import json
import os
import subprocess  # ruff: ignore[suspicious-subprocess-import] - run the launcher's env command.
import sys
from pathlib import Path
from unittest import mock

import pytest

from khufu.adapters.commands import creation_host, supervision
from khufu.adapters.commands.service_argv import worker_argv
from khufu.adapters.commands.worker_inputs import (
    Account,
    Worker,
    WorkerInspectionError,
    WorkerPolicyError,
    current_account,
    worker_environment,
)
from khufu.domain.ledger import Digest
from khufu.domain.supervision import Attempt, Start

_TASK = Attempt(Digest(b"ghillie"), 2)
_INVOCATION = "a" * 32
_ACCOUNT = Account(1000, "alice", "/home/alice")


def _launched(account: Account) -> dict[str, str]:
    """Run the launcher's own env command with a probe instead of the worker.

    Returns
    -------
    dict[str, str]
        The environment that the started interpreter observes.
    """
    argv = worker_argv(Path("/private"), _TASK, account)
    command = argv[argv.index("--") + 1 :]
    prefix = command[: command.index(sys.executable)]
    # Systemd replaces this reference before it starts the command.
    started = [
        item.replace("${INVOCATION_ID}", _INVOCATION)
        for item in (*prefix, sys.executable)
    ]
    assert not any("$" in item for item in started), "Unresolved service variable"
    probe = "import json, os; print(json.dumps(dict(os.environ)))"
    with mock.patch.dict(os.environ, {"CONTAINER_HOST": "remote"}):
        result = subprocess.run(  # ruff: ignore[subprocess-without-shell-equals-true] - fixed env command, no shell.
            [*started, "-I", "-c", probe], check=True, capture_output=True, text=True
        )
    return json.loads(result.stdout)


def _worker(environment: dict[str, str], account: Account = _ACCOUNT) -> Worker:
    """Bind an observed environment to the production search path.

    Returns
    -------
    Worker
        Inputs for the policy check.
    """
    path = worker_environment(account)["PATH"]
    return Worker(account, environment, path, "linux/amd64")


def test_launched_worker() -> None:
    """A worker started by the launcher must pass its own policy check."""
    account = current_account()
    observed = _launched(account)
    creation_host.check_worker(_worker(observed, account))
    assert observed.pop("INVOCATION_ID") == _INVOCATION, "Lost service identity"
    assert observed == worker_environment(account), "Launcher and policy diverged"


@pytest.mark.parametrize("value", ["", "0" * 32, "A" * 32, "a" * 31, "remote"])
def test_invalid_invocation(value: str) -> None:
    """Only a systemd identity may accompany the derived variables."""
    environment = worker_environment(_ACCOUNT) | {"INVOCATION_ID": value}
    with pytest.raises(WorkerPolicyError, match="worker environment"):
        creation_host.check_worker(_worker(environment))


@pytest.mark.parametrize("key", ["CONTAINER_HOST", "KUBECONFIG", "HOME", "PATH"])
def test_override(key: str) -> None:
    """A service identity must not excuse any other variable."""
    environment = _launched(_ACCOUNT) | {key: "/foreign"}
    with pytest.raises(WorkerPolicyError, match="worker environment"):
        creation_host.check_worker(_worker(environment))


@pytest.mark.parametrize(
    "account",
    [
        dc.replace(_ACCOUNT, home="/home/$SHELL"),
        dc.replace(_ACCOUNT, home="/home/%n"),
        dc.replace(_ACCOUNT, home="/home/a b"),
        dc.replace(_ACCOUNT, name="ali${X}ce"),
        dc.replace(_ACCOUNT, uid=0),
    ],
)
def test_unsafe_account(account: Account) -> None:
    """Refuse an account that systemd could expand or that the policy forbids."""
    with pytest.raises(ValueError, match=r"worker (path|environment)"):
        worker_argv(Path("/private"), _TASK, account)


def test_unknown_account() -> None:
    """A failed account lookup must stop before any service request."""
    host = supervision.UserServices(Path("/private"))
    with (
        mock.patch.object(
            supervision, "current_account", side_effect=WorkerInspectionError
        ),
        mock.patch.object(supervision, "_systemd_run") as run,
    ):
        assert host.start(_TASK) is Start.INVALID, "Started without an account"
    run.assert_not_called()
