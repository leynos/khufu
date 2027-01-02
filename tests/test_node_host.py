"""Verify the worker policy and deadline around every node read."""

import asyncio
import dataclasses as dc
import sys
import time
import typing as typ
from unittest import mock

import cuprum
import pytest

from khufu.adapters.commands.node_host import Host
from khufu.domain.bootstrap import TargetMismatchError
from tests.node_fixture import (
    BACKEND,
    CONTAINER_QUERY,
    FIRST,
    IMAGE,
    FakePodman,
    inspect_with,
    worker,
)

if typ.TYPE_CHECKING:
    from khufu.adapters.commands.worker_inputs import Worker

_PYTHON = cuprum.Program(sys.executable)
_STALL = cuprum.ProjectSettings(
    name="stalled-podman",
    programs=(_PYTHON,),
    documentation_locations=(),
    noise_rules=(),
)
_python = cuprum.sh.make(_PYTHON, catalogue=cuprum.ProgramCatalogue(projects=(_STALL,)))


def _changed(fault: str) -> Worker:
    """Change one property of a worker that otherwise meets the policy.

    Returns
    -------
    Worker
        For example, another account with its own valid environment.
    """
    base = worker()
    environment = dict(base.environment) | {"CONTAINER_HOST": "remote"}
    return {
        "account": worker(BACKEND.uid + 1),
        "platform": dc.replace(base, platform="linux/arm64"),
        "remote": dc.replace(base, environment=environment),
    }[fault]


@pytest.mark.parametrize("fault", ["account", "platform", "remote"])
@pytest.mark.parametrize("changed_read", [1, 2])
def test_recheck_worker(fault: str, changed_read: int) -> None:
    """A worker that changes before either read must stop that command."""
    workers = [worker()] * (changed_read - 1) + [_changed(fault)]
    lookup = mock.Mock(side_effect=workers)
    podman = FakePodman(FIRST, IMAGE)
    with pytest.raises(TargetMismatchError) as refusal:
        inspect_with(Host(lookup, mock.Mock(), podman))
    assert lookup.call_count == changed_read, "Missed a worker check"
    assert podman.commands == [CONTAINER_QUERY] * (changed_read - 1), (
        "Ran a command as a changed worker"
    )
    reason = "Unexpected worker environment" if fault == "remote" else "worker"
    assert str(refusal.value.__cause__) == reason, "Wrong refusal category"


def test_recheck_tools() -> None:
    """Every read must check the tools selected by the worker's own path."""
    tools = mock.Mock(return_value=())
    podman = FakePodman(FIRST, IMAGE)
    host = Host(worker, tools, podman)
    for _ in range(2):
        asyncio.run(host.read(BACKEND.uid, "linux/amd64", "version"))
    expected = mock.call(BACKEND.uid, worker().search_path)
    assert tools.call_args_list == [expected, expected], "Skipped a tool check"


def test_stalled_child() -> None:
    """A real child that never answers must be cancelled at the deadline."""
    host = Host(
        worker,
        mock.Mock(),
        lambda *_: _python("-I", "-c", "import time; time.sleep(20)"),
        seconds=0.5,
    )
    started = time.monotonic()
    with pytest.raises(TargetMismatchError) as refusal:
        inspect_with(host)
    assert time.monotonic() - started < 10, "Waited for the stalled child"
    assert str(refusal.value.__cause__) == "timeout", "Wrong refusal category"


def test_production_deadline() -> None:
    """The installed adapters must use the documented five-second bound."""
    assert Host(worker, mock.Mock(), FakePodman()).seconds == 5, "Deadline drift"
