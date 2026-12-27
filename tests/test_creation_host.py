"""Verify worker revalidation before creation can dispatch a mutation.

Control tool selection, doctor observations and version changes independently.
The tests exercise creation_host and check that creation.create does not start
its Cuprum pipeline after a failed check.
"""

import asyncio
import os
import typing as typ
from unittest import mock

import pytest

from khufu.adapters import doctor
from khufu.adapters.commands import creation
from khufu.adapters.commands import creation_host as host
from khufu.domain.preflight import assess
from tests.test_environment_create import PRIVATE, TOOLS, _request

if typ.TYPE_CHECKING:
    from pathlib import Path

    from khufu.domain.preflight import Readings


def _revalidate() -> None:
    """Exercise the worker check against one frozen, previously valid request."""
    asyncio.run(host.revalidate(_request()))


def _facts() -> doctor.Evidence:
    """Supply raw facts separately from child-process results.

    Returns
    -------
    doctor.Evidence
        A complete local user session with the tools available.
    """
    readings: Readings = dict.fromkeys(
        (f.code.removesuffix("_UNAVAILABLE") for f in assess({})), True
    )
    for name in TOOLS:
        del readings[name]
    return doctor.Evidence(
        1000,
        readings,
        set(),
        active_store=True,
        available={"podman", "kind", "kubectl", "helm"},
    )


@pytest.mark.parametrize(
    "key",
    [
        "PATH",
        "USER",
        "HOME",
        "LC_CTYPE",
        "XDG_RUNTIME_DIR",
        "DBUS_SESSION_BUS_ADDRESS",
        "TMPDIR",
    ],
)
def test_worker_value(key: str) -> None:
    """A changed allowed variable fails before searching even for printf."""
    account = mock.Mock(pw_name="alice", pw_dir="/home/alice")
    with (
        mock.patch.object(host.os, "geteuid", return_value=1000),
        mock.patch.object(host.pwd, "getpwuid", return_value=account),
        mock.patch.dict(
            os.environ, host.worker_environment() | {key: "/foreign"}, clear=True
        ),
        mock.patch.object(host.shutil, "which") as which,
        pytest.raises(ValueError, match="worker environment"),
    ):
        _revalidate()
    which.assert_not_called()


def test_root() -> None:
    """A root worker cannot derive a baseline."""
    with (
        mock.patch.object(host.os, "geteuid", return_value=0),
        pytest.raises(ValueError, match="environment"),
    ):
        host.worker_environment()


def test_tools(tmp_path: Path) -> None:
    """A writable or symlinked executable fails even at the approved path."""
    tool = tmp_path / "kind"
    tool.touch(mode=0o700)
    assert host._trusted(tool), "Owner-only file must qualify"
    link = tmp_path / "printf"
    link.symlink_to(tool)
    assert not host._trusted(link), "Followed executable link"
    tool.chmod(0o777)
    with (
        mock.patch.object(host.shutil, "which", return_value=str(tool)),
        pytest.raises(ValueError, match="executable"),
    ):
        host._selection("kind")


def test_selection(tmp_path: Path) -> None:
    """Resolve five distinct fixture tools in order despite a shadow printf."""
    system, local = tmp_path / "system", tmp_path / "local"
    system.mkdir(mode=0o700)
    local.mkdir(mode=0o700)
    tools = (
        system / "printf",
        local / "kind",
        local / "kubectl",
        system / "podman",
        system / "helm",
    )
    for path in (*tools, local / "printf"):
        path.touch(mode=0o700)
    trusted = host._trusted

    def protected(path: Path) -> bool:
        """Isolate only the runner directories above the fixture root.

        Returns
        -------
        bool
            Real permission checks for every fixture directory and file.
        """
        return path in tmp_path.parents or trusted(path)

    controlled = {"PATH": os.pathsep.join((str(system), str(local)))}
    with (
        mock.patch.object(host, "worker_environment", return_value=controlled),
        mock.patch.dict(os.environ, controlled, clear=True),
        mock.patch.object(host, "_trusted", side_effect=protected),
    ):
        selected = host._tools()
        assert [item[1] for item in selected] == [
            path.stat().st_ino for path in tools
        ], "Unexpected selected executables"
        local.chmod(0o777)
        with pytest.raises(ValueError, match="executable"):
            host._tools()


def test_search_path() -> None:
    """An account receives the system directory before its own tools."""
    account = mock.Mock(pw_name="alice", pw_dir="/home/alice")
    with (
        mock.patch.object(host.os, "geteuid", return_value=1000),
        mock.patch.object(host.pwd, "getpwuid", return_value=account),
    ):
        assert host.worker_environment()["PATH"] == "/usr/bin:/home/alice/.local/bin", (
            "Untrusted search path"
        )


def test_recheck() -> None:
    """Recheck versions without initializing a store or running Podman info."""
    with (
        mock.patch.object(host, "_tools", return_value=()),
        mock.patch.object(doctor, "collect", return_value=_facts()),
        mock.patch.object(doctor, "query", return_value=TOOLS) as query,
        mock.patch.object(host.os, "uname", return_value=mock.Mock(machine="x86_64")),
    ):
        _revalidate()
    query.assert_awaited_once()
    commands = query.await_args_list[0].args[0]
    expected = [
        ("podman", ("--version",)),
        ("kind", ("version",)),
        ("kubectl", ("version", "--client")),
        ("helm", ("version", "--short")),
    ]
    actual = [(str(c.program), c.argv) for c in commands]
    assert actual == expected, "Unexpected worker command"


@pytest.mark.parametrize("active", [False, None])
def test_unverified_store(*, active: bool | None) -> None:
    """Fresh passive evidence overrides stale positives before creation."""
    source = _facts()
    source = doctor.Evidence(
        source.uid, source.readings, source.session, active, source.available
    )
    with (
        mock.patch.object(host, "_tools", return_value=()),
        mock.patch.object(doctor, "collect", return_value=source),
        mock.patch.object(doctor, "query", return_value=TOOLS) as query,
        mock.patch.object(creation.cuprum.Pipeline, "run") as run,
        pytest.raises(ValueError, match="prerequisites"),
    ):
        asyncio.run(creation.create(_request(), PRIVATE))
    query.assert_awaited_once()
    commands = query.await_args_list[0].args[0]
    assert all(c.program != "podman" for c in commands), "Unverified store probed"
    run.assert_not_called()


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("KIND_VERSION", "0.31.0"),
        ("PODMAN_VERSION", "5.0.0"),
        ("KUBECTL_VERSION", None),
        ("HELM_VERSION", "4.1.0"),
        ("IP_FORWARD", False),
        ("PODMAN_LOCAL", False),
    ],
)
def test_prelaunch_refusal(key: str, *, value: str | bool | None) -> None:
    """An old valid request cannot bypass the worker's own observations."""
    with (
        mock.patch.object(host, "_tools", return_value=()),
        mock.patch.object(doctor, "collect", return_value=_facts()),
        mock.patch.object(doctor, "query", return_value=TOOLS | {key: value}),
        mock.patch.object(creation.cuprum.Pipeline, "run") as run,
        pytest.raises(ValueError, match=r"platform|prerequisites"),
    ):
        asyncio.run(creation.create(_request(), PRIVATE))
    run.assert_not_called()


def test_replaced_tool() -> None:
    """Replacing a selected executable after its version probe blocks launch."""
    with (
        mock.patch.object(host, "_tools", side_effect=[("original",), ("changed",)]),
        mock.patch.object(doctor, "collect", return_value=_facts()),
        mock.patch.object(
            doctor, "inspect_async", return_value=_facts().readings | TOOLS
        ),
        mock.patch.object(host.os, "uname", return_value=mock.Mock(machine="x86_64")),
        pytest.raises(ValueError, match="inputs changed"),
    ):
        _revalidate()
