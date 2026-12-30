"""Observe creation routes against owner-only files and controlled Podman reads."""

import asyncio
import errno
import ipaddress
import os
from pathlib import Path
from unittest import mock

import cmd_mox
import pytest
from hypothesis import given
from hypothesis import strategies as st

from khufu.adapters import client_document, private_kubeconfig
from khufu.adapters.commands import ClusterTarget, node_inspection, node_transport
from khufu.adapters.commands.node_inspection import inspect_route
from khufu.domain import environment
from khufu.domain.bootstrap import TargetMismatchError
from khufu.schemas.envelope import Exit, Failure
from tests import test_node_inspection as fixture
from tests.test_client_document import document

_HOST = "127.0.0.1"
_URL = "https://127.0.0.1:39121"
_BINDING = '[{"HostIp":"127.0.0.1","HostPort":"39121"}]'
_STATUS = f"{fixture._CONTAINER} {fixture._CONFIG} true false "
_ROUTE = _STATUS + _BINDING + " " + _BINDING + "\n"
_TEMPLATE = (
    "{{.Id}} {{.Image}} {{.State.Running}} {{.State.Paused}} "
    '{{json (index .HostConfig.PortBindings "6443/tcp")}} '
    '{{json (index .NetworkSettings.Ports "6443/tcp")}}'
)


_FACTS = node_inspection.NodeFacts(
    fixture._CONTAINER, fixture._CONFIG, fixture._DIGEST, "linux/amd64", fixture._PIN
)


def _install(root: Path, name: str, port: str = "39121") -> ClusterTarget:
    """Install a real private file with inert test data.

    Returns
    -------
    ClusterTarget
        The selector for a single loopback context.
    """
    target = ClusterTarget(str(root / name / "kubeconfig"), f"kind-{name}")
    data = document(target.context).replace(b"39121", port.encode())
    assert private_kubeconfig.publish(target, data) is None, (
        "Control publication failed"
    )
    return target


@pytest.fixture
def target(tmp_path: Path) -> ClusterTarget:
    """Use a separate private file per case.

    Returns
    -------
    ClusterTarget
        A fresh Episodic selector.
    """
    return _install(tmp_path, "episodic")


def _run(
    target: ClusterTarget,
    name: str = "episodic",
    inherited: dict[str, str] | None = None,
) -> tuple[str, node_inspection.NodeFacts] | Failure:
    """Observe exactly one candidate.

    Returns
    -------
    tuple[str, node_inspection.NodeFacts] | Failure
        The confirmed URL and attributed facts or a classified selector failure.
    """
    return asyncio.run(
        inspect_route(
            environment.candidate(name), fixture._ORIGIN, target, inherited or {}
        )
    )


@pytest.mark.parametrize("name", ["episodic", "ghillie"])
def test_vector(name: str, tmp_path: Path) -> None:
    """Exercise all three commands before accepting the selected endpoint."""
    selected = _install(tmp_path, name)
    replies = iter([fixture._FIRST, fixture._IMAGE, _ROUTE])
    with (
        mock.patch.dict(
            os.environ, {"HOME": str(tmp_path), "PATH": "/usr/bin:/bin"}, clear=True
        ),
        mock.patch.object(
            node_inspection, "current_worker", return_value=fixture._worker()
        ) as workers,
        mock.patch.object(node_inspection, "identities", return_value=()) as tools,
        cmd_mox.CmdMox() as mox,
    ):
        podman = mox.mock("podman").times(3).runs(lambda _: (next(replies), "", 0))
        mox.replay()
        result = _run(selected, name, private_kubeconfig.selectors(selected))
    assert workers.call_count == tools.call_count == 3, "Missed worker revalidation"
    assert result == (_URL, _FACTS), "Failed to compare running route"
    expected = [
        ("container", "{{.Id}} {{.Image}} {{.ImageDigest}}", fixture._CONTAINER),
        (
            "image",
            "{{.Id}} {{.Digest}} {{.Os}}/{{.Architecture}} {{json .RepoDigests}}",
            fixture._CONFIG,
        ),
        ("container", _TEMPLATE, fixture._CONTAINER),
    ]
    assert [tuple(call.args) for call in podman.invocations] == [
        ("--remote=false", kind, "inspect", "--format", template, key)
        for kind, template, key in expected
    ], "Unexpected command sequence"
    assert all("KUBECONFIG" not in call.env for call in podman.invocations), (
        "Leaked selector"
    )


@pytest.mark.parametrize("fault", ["context", "mode", "io", "kubeconfig", "helm"])
def test_select_before_probe(target: ClusterTarget, fault: str) -> None:
    """Classify private selection without issuing even the first command."""
    if fault == "mode":
        Path(target.kubeconfig).chmod(0o644)
    inherited = {
        "kubeconfig": {"KUBECONFIG": "foreign"},
        "helm": {"HELM_KUBECONTEXT": "foreign"},
    }.get(fault, {})
    with (
        mock.patch.object(node_inspection, "_read") as read,
        mock.patch.object(
            private_kubeconfig,
            "_verify",
            wraps=private_kubeconfig._verify,
            side_effect=OSError(errno.EIO, "foreign") if fault == "io" else None,
        ),
    ):
        result = _run(
            target, "ghillie" if fault == "context" else "episodic", inherited
        )
    read.assert_not_awaited()
    assert isinstance(result, Failure), "Selector accepted"
    expected = (
        (Exit.EXECUTION_FAILURE, "SELECTION_FAILED")
        if fault == "io"
        else (Exit.POLICY_REFUSAL, "UNSAFE_TARGET")
    )
    assert (result.exit, result.code) == expected, "Wrong selector failure"
    assert "foreign" not in repr(result), "Leaked private selection"


@pytest.mark.parametrize(
    "line",
    [
        _ROUTE.replace("true", "false"),
        _ROUTE.replace("false", "true"),
        _ROUTE.replace("true", "1"),
        _ROUTE.replace("false", "False"),
        _ROUTE.replace(fixture._CONFIG, "d" * 64),
        _ROUTE.replace(fixture._CONTAINER, "d" * 64),
        _ROUTE.replace("39121", "39122"),
        _ROUTE.replace("39121", "39122", 1),
        _ROUTE.replace(_HOST, str(ipaddress.IPv4Address(0))),
        _ROUTE.replace(_HOST, "127.0.0.2"),
        _ROUTE + _ROUTE,
        _ROUTE[:-1],
        "",
        *[
            _STATUS + _BINDING + " " + bad + "\n"
            for bad in (
                "null",
                "[]",
                "[",
                "foreign",
                _BINDING.replace("39121", "39122"),
                _BINDING.replace('"HostIp"', '"HostIp":"foreign","HostIp"'),
                _BINDING.replace('"HostIp"', '"extra":"foreign","HostIp"'),
                _BINDING.replace('"39121"', "39121"),
                _BINDING.replace("39121", "039121"),
                _BINDING.replace("39121", r"\uff13\uff19\uff11\uff12\uff11"),
                _BINDING[:-1] + "," + _BINDING[1:],
            )
        ],
    ],
)
def test_changed(target: ClusterTarget, line: str) -> None:
    """A fresh inspection must reject changed or ambiguous evidence."""
    records = [fixture._FIRST, fixture._IMAGE]
    with mock.patch.object(
        node_inspection, "_read", side_effect=[*records, _ROUTE, *records, line]
    ) as read:
        assert _run(target) == (_URL, _FACTS), "Positive control failed"
        with pytest.raises(TargetMismatchError) as error:
            _run(target)
    assert read.await_count == 6, "Skipped fresh identity"
    assert "foreign" not in str(error.value), "Raw data disclosed"
    assert Path(target.kubeconfig).read_bytes() == document(target.context), (
        "Altered file"
    )


def test_replacement(target: ClusterTarget) -> None:
    """Compare the verified descriptor even if its path now selects another file."""
    path = Path(target.kubeconfig)
    newer = _install(path.parent.parent, "other", "39122")
    replacement = Path(newer.kubeconfig)
    replacement.write_bytes(document(target.context).replace(b"39121", b"39122"))
    check = client_document.validate

    def swap(payload: bytes, context: str) -> str:
        """Switch the path once the original bytes have been read.

        Returns
        -------
        str
            First validated endpoint.
        """
        replacement.replace(path)
        return check(payload, context)

    with (
        mock.patch.object(client_document, "validate", side_effect=swap) as validate,
        mock.patch.object(
            node_inspection,
            "_read",
            side_effect=[fixture._FIRST, fixture._IMAGE, _ROUTE],
        ),
    ):
        assert _run(target) == (_URL, _FACTS), "Reopened a different private file"
    validate.assert_called_once()
    assert b"39122" in path.read_bytes(), "Replacement not exercised"


@pytest.mark.parametrize("port", ["1", "65535", "0", "65536", "01"])
def test_ports(tmp_path: Path, port: str) -> None:
    """Validate the selected port before reading matching engine output."""
    selected = _install(tmp_path, "episodic", port)
    with mock.patch.object(
        node_inspection,
        "_read",
        side_effect=[fixture._FIRST, fixture._IMAGE, _ROUTE.replace("39121", port)],
    ) as read:
        result = _run(selected)
    if port in {"1", "65535"}:
        assert result == (f"https://127.0.0.1:{port}", _FACTS), "Rejected boundary"
    else:
        assert isinstance(result, Failure), "Invalid port"
        read.assert_not_awaited()


@pytest.mark.parametrize("error", [asyncio.CancelledError, TimeoutError, OSError])
def test_cancel(target: ClusterTarget, error: type[BaseException]) -> None:
    """Preserve cancellation and bound failures at the final command."""
    expected = (
        asyncio.CancelledError
        if error is asyncio.CancelledError
        else TargetMismatchError
    )
    with (
        mock.patch.object(
            node_inspection,
            "_read",
            side_effect=[fixture._FIRST, fixture._IMAGE, error("foreign")],
        ) as read,
        pytest.raises(expected) as caught,
    ):
        _run(target)
    assert read.await_count == 3, "Missing route command"
    if expected is TargetMismatchError:
        assert "foreign" not in str(caught.value), "Private error leaked"


@given(st.integers(min_value=1, max_value=65535))
def test_binding(port: int) -> None:
    """Accept every TCP port only in its canonical string representation."""
    binding = {"HostIp": _HOST, "HostPort": str(port)}
    assert node_inspection._binding([binding]) == f"https://127.0.0.1:{port}", (
        "Port drift"
    )
    assert node_inspection._binding([binding, binding]) is None, "Ambiguous bindings"
    with pytest.raises(ValueError, match="Unsafe Kubernetes configuration"):
        node_inspection._binding([binding | {"HostPort": f"0{port}"}])


@pytest.mark.parametrize(
    "both",
    [
        "null",
        "[]",
        "[null]",
        '[{"HostPort":"39121"}]',
        _BINDING.replace('"39121"', "39121"),
        _BINDING.replace('"HostIp"', '"extra":"foreign","HostIp"'),
    ],
)
def test_consistent_invalid_bindings(target: ClusterTarget, both: str) -> None:
    """Agreement alone cannot supply the required address, port and shape."""
    line = _STATUS + both + " " + both + "\n"
    with (
        mock.patch.object(
            node_inspection, "_read", side_effect=[fixture._FIRST, fixture._IMAGE, line]
        ) as read,
        pytest.raises(TargetMismatchError),
    ):
        _run(target)
    assert read.await_count == 3, "Missing binding check"


def test_route_refusal(target: ClusterTarget) -> None:
    """The third read retains its bounded transport category."""
    fault = node_transport.RefusalError("stderr")
    with (
        mock.patch.object(
            node_inspection,
            "_read",
            side_effect=[fixture._FIRST, fixture._IMAGE, fault],
        ) as read,
        pytest.raises(TargetMismatchError) as caught,
    ):
        _run(target)
    assert read.await_count == 3, "Missing route read"
    assert caught.value.__cause__ is fault, "Lost bounded transport refusal"


async def _interrupt_route(
    target: ClusterTarget, marker: Path, *, cancel: bool
) -> None:
    """Wait for the route child before testing cancellation or its own deadline."""
    loop = asyncio.get_running_loop()
    started = loop.time()
    task = asyncio.create_task(
        inspect_route(environment.candidate("episodic"), fixture._ORIGIN, target, {})
    )
    async with asyncio.timeout(9):
        while not await asyncio.to_thread(marker.exists) and not task.done():
            await asyncio.wait({task}, timeout=0.01)
        assert not task.done(), "Route did not block"
        pid = int(await asyncio.to_thread(marker.read_text))
        process = Path("/proc") / str(pid)
        assert await asyncio.to_thread(process.exists), "Route child missing"
        if cancel:
            task.cancel()
            await asyncio.wait({task}, timeout=2)
            assert task.done(), "Cancellation exceeded its bound"
            with pytest.raises(asyncio.CancelledError):
                await task
        else:
            with pytest.raises(TargetMismatchError) as caught:
                await task
            cause = caught.value.__cause__
            assert isinstance(cause, node_transport.RefusalError), "Missing refusal"
            assert str(cause) == "timeout", "Unexpected refusal"
            assert loop.time() - started >= 5, "Premature deadline"
        assert not await asyncio.to_thread(process.exists), (
            "Route child survived interruption"
        )


@pytest.mark.parametrize("cancel", [True, False], ids=["cancel", "deadline"])
def test_in_flight(
    target: ClusterTarget,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    *,
    cancel: bool,
) -> None:
    """Drive the production transport against a blocking final executable."""
    command = tmp_path / "podman"
    command.write_text(
        "#!/bin/sh\n"
        'case "$5" in\n'
        f"  *ImageDigest*) printf '%s' '{fixture._FIRST}' ;;\n"
        f"  *RepoDigests*) printf '%s' '{fixture._IMAGE}' ;;\n"
        '  *PortBindings*) echo "$$" > "$HOME/pid"; '
        '/usr/bin/mv "$HOME/pid" "$HOME/route.pid"; exec /usr/bin/sleep 15 ;;\n'
        "  *) exit 2 ;;\n"
        "esac\n"
    )
    command.chmod(0o700)
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("PATH", str(tmp_path))
    with (
        mock.patch.object(
            node_inspection, "current_worker", return_value=fixture._worker()
        ),
        mock.patch.object(node_inspection, "identities", return_value=()),
    ):
        asyncio.run(_interrupt_route(target, tmp_path / "route.pid", cancel=cancel))
