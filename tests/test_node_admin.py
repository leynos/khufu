"""Require a fresh node-admin query after private selection and CA agreement."""

import asyncio
import os
import typing as typ
from unittest import mock

import pytest
from cmd_mox import CmdMox

from khufu.adapters.commands import ClusterTarget
from khufu.adapters.commands import node_inspection as inspect
from khufu.domain import bootstrap, environment
from khufu.schemas.envelope import Failure
from tests import test_node_ca as ca
from tests import test_node_inspection as node

if typ.TYPE_CHECKING:
    from pathlib import Path

_UID = "12345678-abcd-0000-0000-000000000001"
_READS = (*ca._PROBES, ca._FIRST.decode())


def _observe(
    target: ClusterTarget, name: str = "episodic"
) -> bootstrap.Administrator | Failure:
    """Read through the real selection path.

    Returns
    -------
    bootstrap.Administrator | Failure
        Only the public observation or a selection refusal.
    """
    return asyncio.run(
        inspect.inspect_admin(environment.candidate(name), node._ORIGIN, target, {})
    )


def assert_worker_checks(workers: mock.Mock, tools: mock.Mock, count: int) -> None:
    """Require fresh worker and executable validation for each observation."""
    worker = node._worker()
    expected = mock.call(worker.account.uid, worker.search_path)
    assert workers.call_args_list == [mock.call()] * count, "Worker recheck skipped"
    assert tools.call_args_list == [expected] * count, "Wrong tool selection"


@pytest.mark.parametrize(
    ("name", "diagnostic", "status"),
    [
        ("episodic", "", 0),
        ("ghillie", "", 0),
        ("episodic", "foreign", 0),
        ("ghillie", "", 1),
    ],
)
def test_query(tmp_path: Path, name: str, diagnostic: str, status: int) -> None:
    """Check argv, worker revalidation and refusals despite a valid UID."""
    selected = ca._target(tmp_path, name)
    replies = iter([*((item, "", 0) for item in _READS), (_UID, diagnostic, status)])
    with (
        mock.patch.dict(
            os.environ, {"HOME": str(tmp_path), "PATH": "/usr/bin:/bin"}, clear=True
        ),
        mock.patch.object(inspect, "identities", return_value=()) as tools,
        mock.patch.object(
            inspect, "current_worker", return_value=node._worker()
        ) as workers,
        CmdMox() as mox,
    ):
        podman = mox.mock("podman")
        podman.times(5).runs(lambda _: next(replies))
        mox.replay()
        if diagnostic or status:
            with pytest.raises(bootstrap.TargetMismatchError) as caught:
                _observe(selected, name)
            expected_reason = "status" if status else "stderr"
            assert str(caught.value.__cause__) == expected_reason, "Wrong refusal"
        else:
            assert _observe(selected, name) == bootstrap.Administrator(
                node._CONTAINER, bootstrap.Marker(ca._DIGEST, _UID)
            ), "Incorrect administrator"
    assert_worker_checks(workers, tools, 5)
    calls = [tuple(event.args) for event in podman.invocations]
    assert [args[1] for args in calls] == [
        "container",
        "image",
        "container",
        "exec",
        "exec",
    ], "Unexpected order"
    expected = (
        "--remote=false",
        "exec",
        node._CONTAINER,
        "kubectl",
        "get",
        "namespace",
        "kube-system",
        "--kubeconfig",
        "/etc/kubernetes/admin.conf",
        "--context",
        f"kubernetes-admin@{name}",
        "--request-timeout=3s",
        "--output",
        "jsonpath={.metadata.uid}",
    )
    assert calls[-1] == expected, "Unexpected node-admin command"


@pytest.mark.parametrize(
    "value",
    [
        "",
        _UID.upper(),
        _UID + "\n",
        _UID + _UID,
        "foreign" * 3000,
        TimeoutError(),
        OSError("foreign"),
    ],
)
def test_refusal(tmp_path: Path, value: str | Exception) -> None:
    """Retain neither malformed input nor exception details."""
    selected = ca._target(tmp_path)
    with (
        mock.patch.object(inspect, "_read", side_effect=[*_READS, value]) as read,
        pytest.raises(bootstrap.TargetMismatchError) as caught,
    ):
        _observe(selected)
    assert read.await_count == 5, "Did not reach query"
    assert "foreign" not in str(caught.value), "Raw input retained"
    assert caught.value.__context__ is None, "Raw input retained"


def test_changes(tmp_path: Path) -> None:
    """Observe a changed namespace and propagate cancellation on a later read."""
    selected = ca._target(tmp_path)
    second = _UID[:-1] + "2"
    answers = [*_READS, _UID, *_READS, second, *_READS, asyncio.CancelledError]
    with mock.patch.object(inspect, "_read", side_effect=answers) as read:
        for uid in (_UID, second):
            result = _observe(selected)
            assert isinstance(result, bootstrap.Administrator), "Failed observation"
            assert result.marker.uid == uid, "Stale UID"
        with pytest.raises(asyncio.CancelledError):
            _observe(selected)
    assert read.await_count == 15, "Incomplete observation"


def test_before_query(tmp_path: Path) -> None:
    """A conflicting context, changed container or different CA stops the read."""
    selected = ca._target(tmp_path)
    changed = node._FIRST.replace(node._CONTAINER, node._CONFIG)
    with mock.patch.object(
        inspect, "_read", side_effect=[changed, *ca._PROBES, ca._SECOND.decode()]
    ) as read:
        assert isinstance(_observe(selected, "ghillie"), Failure), (
            "Accepted wrong context"
        )
        read.assert_not_awaited()
        for expected in (1, 5):
            with pytest.raises(bootstrap.TargetMismatchError):
                _observe(selected)
            assert read.await_count == expected, "Unexpected dependent read"
