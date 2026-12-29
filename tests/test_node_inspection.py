"""Exercise the private node projection without contacting an engine."""

import asyncio
import dataclasses as dc
import json
import os
import typing as typ
from unittest import mock

import cmd_mox
import pytest
from hypothesis import given
from hypothesis import strategies as st

from khufu.adapters.commands import node_inspection as node
from khufu.adapters.commands.worker_inputs import Account, Worker, worker_environment
from khufu.domain import bootstrap, environment
from khufu.domain.bootstrap import TargetMismatchError

if typ.TYPE_CHECKING:
    from pathlib import Path

    import cuprum

_CONTAINER = "c" * 64
_CONFIG = "a" * 64
_DIGEST = "sha256:" + "b" * 64
_PIN = (
    "docker.io/kindest/node@sha256:"
    "3489c7674813ba5d8b1a9977baea8a6e553784dab7b84759d1014dbd78f7ebd5"
)
_ALIAS = "localhost:5000/example/node@" + _DIGEST
_BACKEND = bootstrap.Backend(1000, "e" * 64, "d" * 64, local_rootless=True)
_ORIGIN = bootstrap.Origin(_BACKEND, absent=True, created_container=_CONTAINER)
_FIRST = f"{_CONTAINER} {_CONFIG} {_DIGEST}\n"
_SECOND = f"{_CONFIG} {_DIGEST} linux/amd64 "
_IMAGE = _SECOND + json.dumps([_ALIAS, _PIN]) + "\n"


def _worker() -> Worker:
    """Supply a synthetic worker with the exact production policy.

    Returns
    -------
    Worker
        Explicit host selection independent of the test runner.
    """
    account = Account(_BACKEND.uid, "observer", "/home/observer")
    return Worker(
        account=account,
        environment=worker_environment(account),
        search_path="/usr/bin:/home/observer/.local/bin",
        platform="linux/amd64",
    )


def _run(origin: bootstrap.Origin = _ORIGIN, name: str = "episodic") -> node.NodeFacts:
    """Use the packaged candidate shared by both consumers.

    Returns
    -------
    node.NodeFacts
        Only observations supported by the two reads.
    """
    return asyncio.run(node.inspect_node(environment.candidate(name), origin))


@pytest.mark.parametrize("fault", ["success", "status", "stderr", "overflow", "id"])
def test_transport(
    fault: str, tmp_path: Path, capfd: pytest.CaptureFixture[str]
) -> None:
    """Intercept the exact command pair and require early refusal on uncertainty."""
    clean = {"HOME": str(tmp_path), "PATH": "/usr/bin:/bin"}
    args = ("inspect", "--format")
    container = _FIRST.replace(_CONTAINER, _CONFIG) if fault == "id" else _FIRST
    with (
        mock.patch.dict(os.environ, clean, clear=True),
        mock.patch.object(node, "current_worker", return_value=_worker()),
        mock.patch.object(node, "identities", return_value=()),
        cmd_mox.CmdMox() as mox,
    ):
        podman = mox.mock("podman")
        expected = [
            (
                "--remote=false",
                "container",
                *args,
                "{{.Id}} {{.Image}} {{.ImageDigest}}",
                _CONTAINER,
            )
        ]
        replies = [
            (
                container,
                "private" if fault == "stderr" else "",
                int(fault == "status"),
            )
        ]
        if fault in {"success", "overflow"}:
            expected.append((
                "--remote=false",
                "image",
                *args,
                "{{.Id}} {{.Digest}} {{.Os}}/{{.Architecture}} {{json .RepoDigests}}",
                _CONFIG,
            ))
            # Keep the JSON valid so only the transport bound rejects it.
            image = _IMAGE[:-1].ljust(16384) + "\n" if fault == "overflow" else _IMAGE
            replies.append((image, "", 0))
        podman.times(len(expected)).runs(lambda _: replies.pop(0))
        mox.replay()
        if fault == "success":
            assert _run() == node.NodeFacts(
                _CONTAINER, _CONFIG, _DIGEST, "linux/amd64", _PIN
            ), "Projected incorrect identity"
        else:
            with pytest.raises(TargetMismatchError) as refusal:
                _run()
            _check_reason(fault, refusal.value)
    assert [tuple(call.args) for call in podman.invocations] == expected, (
        "Unexpected inspect sequence"
    )
    assert all("CONTAINER_HOST" not in call.env for call in podman.invocations), (
        "Inherited remote selector"
    )
    assert "private" not in repr(capfd.readouterr()), "Leaked diagnostic"


@given(st.text(max_size=70))
def test_invalid_identifier(value: str) -> None:
    """Invalid caller input cannot reach command construction."""
    with (
        mock.patch.object(node, "_podman") as command,
        pytest.raises(TargetMismatchError),
    ):
        _run(dc.replace(_ORIGIN, created_container="!" + value))
    command.assert_not_called()


@pytest.mark.parametrize(
    "origin",
    [
        dc.replace(_ORIGIN, created_container=value)
        for value in (
            _CONTAINER[:-1],
            _CONTAINER + "a",
            _CONTAINER.upper(),
            "preview",
            "--help",
        )
    ]
    + [
        dc.replace(_ORIGIN, absent=False),
        dc.replace(_ORIGIN, backend=dc.replace(_BACKEND, uid=1001)),
        dc.replace(_ORIGIN, backend=dc.replace(_BACKEND, local_rootless=False)),
    ],
)
def test_origin(origin: bootstrap.Origin) -> None:
    """Even a clean worker must reject unbound or partial origin evidence."""
    with (
        mock.patch.object(node, "current_worker", return_value=_worker()),
        mock.patch.object(node, "_podman") as command,
        pytest.raises(TargetMismatchError),
    ):
        _run(origin)
    command.assert_not_called()


@pytest.mark.parametrize(
    "first",
    [
        "",
        _FIRST[:-1],
        _FIRST + _FIRST,
        _FIRST.replace(_CONFIG, _CONFIG[:12]),
        _FIRST.replace(_DIGEST, "sha256:abc"),
        _FIRST.replace(_CONTAINER, _CONFIG),
    ],
)
def test_stop(first: str) -> None:
    """Refuse before using an uncertain config identifier."""
    with (
        mock.patch.object(node, "_read", return_value=first) as read,
        pytest.raises(TargetMismatchError),
    ):
        _run()
    read.assert_awaited_once()


@pytest.mark.parametrize(
    "second",
    [
        _IMAGE.replace(_CONFIG, _CONTAINER),
        _IMAGE.replace(_DIGEST, "sha256:" + "d" * 64, 1),
        _IMAGE.replace("amd64", "arm64"),
        _IMAGE + _IMAGE,
        _IMAGE[:-1],
        "",
        _IMAGE.replace("kindest", "alien"),
        _SECOND + "null\n",
        _SECOND + "[\n",
        *[
            _SECOND + json.dumps(data) + "\n"
            for data in (
                [],
                _PIN,
                {_PIN: 1},
                [_PIN, False],
                [_PIN, _PIN],
                ["bad", _PIN],
            )
        ],
    ],
)
def test_image(second: str) -> None:
    """Require independent identity, digest, platform and pin checks."""
    _reject_image(second)


def _reject_image(second: str) -> None:
    """Require refusal only after both inspection commands have run."""
    with (
        mock.patch.object(node, "_read", side_effect=[_FIRST, second]) as read,
        pytest.raises(TargetMismatchError),
    ):
        _run()
    assert read.await_count == 2, "Did not reach image comparison"


@pytest.mark.parametrize("name", ["episodic", "ghillie"])
@pytest.mark.parametrize("removed", [False, True])
def test_repeat(name: str, *, removed: bool) -> None:
    """Read fresh evidence, accepting reordered aliases until replacement."""
    reordered = _SECOND + json.dumps([_PIN, _ALIAS]) + "\n"
    changed = _FIRST.replace(_CONTAINER, _CONFIG)
    last = OSError() if removed else changed
    with mock.patch.object(
        node, "_read", side_effect=[_FIRST, _IMAGE, _FIRST, reordered, last]
    ) as read:
        first = _run(name=name)
        assert _run(name=name) == first, "Order influenced comparison"
        with pytest.raises(TargetMismatchError):
            _run(name=name)
    container = mock.call(_BACKEND.uid, "linux/amd64", "container", _CONTAINER)
    image = mock.call(_BACKEND.uid, "linux/amd64", "image", _CONFIG)
    assert read.await_args_list == [container, image] * 2 + [container], "Stale target"


@pytest.mark.parametrize("error", [TimeoutError, OSError, asyncio.CancelledError])
def test_interruption(error: type[BaseException]) -> None:
    """Convert command failures to refusal while preserving cancellation."""
    expected = (
        asyncio.CancelledError
        if error is asyncio.CancelledError
        else TargetMismatchError
    )
    run = mock.AsyncMock(side_effect=error)
    with (
        mock.patch.object(node, "current_worker", return_value=_worker()),
        mock.patch.object(node, "identities", return_value=()),
        mock.patch.object(node, "_podman", return_value=mock.Mock(run=run)),
        pytest.raises(expected),
    ):
        _run()
    run.assert_awaited_once()


@pytest.mark.parametrize("fault", ["remote", "platform", "initial"])
def test_recheck_worker(fault: str) -> None:
    """Refuse platform drift or a remote override before the next command."""
    worker = _worker()
    changed = dc.replace(
        worker, environment=dict(worker.environment) | {"CONTAINER_HOST": "remote"}
    )
    if fault != "remote":
        changed = dc.replace(worker, platform="linux/arm64")
    lookups = [changed if fault == "initial" else worker, changed]
    out = node.ByteSink()
    out.write(_FIRST)
    image = node.ByteSink()
    image.write(_IMAGE)
    sinks = [out, node.ByteSink(), image, node.ByteSink()]
    run = mock.AsyncMock(return_value=mock.Mock(exit_code=0))
    with (
        mock.patch.object(node, "current_worker", side_effect=lookups) as workers,
        mock.patch.object(node, "identities", return_value=()) as tools,
        mock.patch.object(node, "_podman", return_value=mock.Mock(run=run)) as command,
        mock.patch.object(node, "ByteSink", side_effect=sinks),
        pytest.raises(TargetMismatchError),
    ):
        _run()
    if fault == "initial":
        workers.assert_called_once()
        tools.assert_not_called()
        command.assert_not_called()
        return
    assert workers.call_count == 2, "Missed second worker check"
    tools.assert_called_once_with(1000, worker.search_path)
    template = "{{.Id}} {{.Image}} {{.ImageDigest}}"
    command.assert_called_once_with(
        "--remote=false", "container", "inspect", "--format", template, _CONTAINER
    )


@pytest.mark.parametrize("size", [16384, 16385, 100000])
def test_capture(size: int) -> None:
    """Distinguish permitted JSON whitespace from an otherwise valid overflow."""
    image = _IMAGE[:-1].ljust(size - 1) + "\n"
    outputs = iter((_FIRST, image))
    observed = []

    def record(
        *, context: cuprum.ExecutionContext, capture: bool, echo: bool
    ) -> mock.Mock:
        """Simulate a child writing through the supplied sinks.

        Returns
        -------
        mock.Mock
            A successful process result.
        """
        assert echo, "Lost stream routing"
        assert not capture, "Unbounded process capture"
        output = context.stdout_sink
        assert isinstance(output, node.ByteSink), "Lost byte bound"
        output.write(next(outputs))
        observed.append(output.tell())
        return mock.Mock(exit_code=0, spec_set=["exit_code"])

    with (
        mock.patch.object(node, "current_worker", return_value=_worker()),
        mock.patch.object(node, "identities", return_value=()),
        mock.patch.object(
            node,
            "_podman",
            return_value=mock.Mock(run=mock.AsyncMock(side_effect=record)),
        ),
        mock.patch.object(asyncio, "timeout", wraps=asyncio.timeout) as deadline,
    ):
        if size == 16384:
            assert _run().repository_pin == _PIN, "Rejected exact limit"
        else:
            with pytest.raises(TargetMismatchError):
                _run()
    assert observed == [len(_FIRST), min(size, 16385)], "Truncated projection"
    assert deadline.call_args_list == [mock.call(5), mock.call(5)], (
        "Missing read deadline"
    )


@pytest.mark.parametrize("first", [True, False])
@pytest.mark.parametrize(
    "name",
    [
        "Registry.example.com:5000/team/a__b---c.d",
        "team/a_b",
        "node",
        "a" * 255,
    ],
)
def test_repository_alias(name: str, *, first: bool) -> None:
    """An unrelated valid alias never selects or replaces the required pin."""
    alias = f"{name}@{_DIGEST}"
    pins = [alias, _PIN, _ALIAS] if first else [_PIN, alias]
    image = _SECOND + json.dumps(pins) + "\n"
    with mock.patch.object(node, "_read", side_effect=[_FIRST, image]):
        assert _run().repository_pin == _PIN, "Alias changed the verified pin"
    missing = image.replace(_PIN, _PIN.replace("docker.io", "Docker.io"))
    _reject_image(missing)


@pytest.mark.parametrize("first", [True, False])
@pytest.mark.parametrize(
    "name",
    [
        "registry.example/team/a..b",
        "registry.example/team/a___b",
        "registry.example/team/a-_b",
        "registry.example/team/Upper",
        "registry..example/team/node",
        "-registry.example/team/node",
        "registry.example:\u0661/team/node",
        "a" * 256,
    ],
)
def test_malformed_alias(name: str, *, first: bool) -> None:
    """A malformed alias invalidates even a response containing the exact pin."""
    alias = f"{name}@{_DIGEST}"
    pins = [alias, _PIN] if first else [_PIN, alias]
    image = _SECOND + json.dumps(pins) + "\n"
    _reject_image(image)


def _check_reason(fault: str, error: TargetMismatchError) -> None:
    """Distinguish a wire mismatch from a typed command failure."""
    reason = error.__cause__
    expected = None if fault == "id" else fault
    assert (str(reason) if reason else None) == expected, "Wrong refusal category"
