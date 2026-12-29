"""Verify worker revalidation before creation can dispatch a mutation."""

import asyncio
import dataclasses as dc
import os
import typing as typ
from unittest import mock

import pytest

from khufu.adapters import doctor
from khufu.adapters.commands import creation, worker_tools
from khufu.adapters.commands import creation_host as host
from khufu.adapters.commands import host as commands
from khufu.adapters.commands.worker_inputs import (
    Account,
    Worker,
    WorkerInspectionError,
    WorkerPolicyError,
    worker_environment,
)
from khufu.application.environment import admit
from khufu.domain.preflight import assess
from khufu.schemas.envelope import Exit, Failure
from tests.test_environment_create import PRIVATE, TOOLS, _facts, _request

if typ.TYPE_CHECKING:
    from pathlib import Path

    from khufu.domain.preflight import Readings


_ACCOUNT = Account(1000, "alice", "/home/alice")


def _worker() -> Worker:
    """Prepare a fresh worker without touching process settings.

    Returns
    -------
    Worker
        The exact expected test account values.
    """
    env = worker_environment(_ACCOUNT)
    return Worker(_ACCOUNT, env, env["PATH"], "linux/amd64")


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
    expected = _worker()
    changed = dc.replace(
        expected, environment={**expected.environment, key: "/foreign"}
    )
    with (
        mock.patch.object(host, "identities") as which,
        pytest.raises(WorkerPolicyError, match="worker environment"),
    ):
        asyncio.run(host.probe_and_revalidate(_request(), changed, mock.AsyncMock()))
    which.assert_not_called()


def test_root() -> None:
    """A root worker cannot derive a baseline."""
    with pytest.raises(WorkerPolicyError, match="environment"):
        worker_environment(dc.replace(_ACCOUNT, uid=0))


def test_tools(tmp_path: Path) -> None:
    """A writable or symlinked executable fails even at the approved path."""
    tool = tmp_path / "kind"
    tool.touch(mode=0o700)
    uid = os.geteuid()
    assert worker_tools.trusted(tool, uid), "Owner-only file must qualify"
    link = tmp_path / "printf"
    link.symlink_to(tool)
    assert not worker_tools.trusted(link, uid), "Followed executable link"
    tool.chmod(0o777)
    assert not worker_tools.trusted(tool, uid), "Writable tool accepted"
    with pytest.raises(WorkerPolicyError, match="executable"):
        worker_tools.identities(uid, str(tmp_path))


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
    trusted = worker_tools.trusted

    def protected(path: Path, uid: int) -> bool:
        """Isolate only the runner directories above the fixture root.

        Returns
        -------
        bool
            Real permission checks for every fixture directory and file.
        """
        return path in tmp_path.parents or trusted(path, uid)

    search = os.pathsep.join((str(system), str(local)))
    with mock.patch.object(worker_tools, "trusted", side_effect=protected):
        selected = worker_tools.identities(os.geteuid(), search)
        assert [item[1] for item in selected] == [
            path.stat().st_ino for path in tools
        ], "Unexpected selected executables"
        local.chmod(0o777)
        with pytest.raises(WorkerPolicyError, match="executable"):
            worker_tools.identities(os.geteuid(), search)


def test_search_path() -> None:
    """An account receives the system directory before its own tools."""
    assert _worker().search_path == "/usr/bin:/home/alice/.local/bin", (
        "Untrusted search path"
    )


def test_recheck() -> None:
    """Recheck the explicit worker and path before and after the probe."""
    worker = _worker()
    probe = mock.AsyncMock(return_value=_facts())
    with mock.patch.object(host, "identities", return_value=()):
        result = asyncio.run(host.probe_and_revalidate(_request(), worker, probe))
    probe.assert_awaited_once_with(worker)
    assert result is None, "Matching evidence refused"


@pytest.mark.parametrize("active", [True, False, None])
def test_store_selection(*, active: bool | None) -> None:
    """Check doctor command selection separately from worker revalidation."""
    worker = _worker()
    source = doctor.Evidence(
        1000, _facts(), set(), active, {"podman", "kind", "kubectl", "helm"}
    )
    with (
        mock.patch.object(doctor, "collect", return_value=source) as collect,
        mock.patch.object(
            doctor, "query", return_value=TOOLS | {"PODMAN_STORE": not active}
        ) as query,
    ):
        readings = asyncio.run(creation.host_readings(worker))
    collect.assert_called_once_with(1000, worker.environment)
    assert readings["PODMAN_STORE"] is active, "Lost passive store reading"
    query.assert_awaited_once()
    assert query.await_args_list[0].kwargs == {"uid": source.uid}, (
        "Wrong probe identity"
    )
    expected = [
        ("kind", ("version",)),
        ("kubectl", ("version", "--client")),
        ("helm", ("version", "--short")),
    ]
    if active:
        expected.insert(0, ("podman", ("--version",)))
    commands = query.await_args_list[0].args[0]
    actual = [(str(c.program), c.argv) for c in commands]
    assert actual == expected, "Unexpected worker command"


@pytest.mark.parametrize(
    ("key", "value", "reason"),
    [
        ("KIND_VERSION", "0.31.0", "platform"),
        ("PODMAN_VERSION", "5.0.0", "platform"),
        ("KUBECTL_VERSION", None, "prerequisites"),
        ("HELM_VERSION", "4.1.0", "platform"),
        ("IP_FORWARD", False, "prerequisites"),
        ("PODMAN_LOCAL", False, "prerequisites"),
        ("PODMAN_STORE", None, "prerequisites"),
        ("PODMAN_STORE", False, "prerequisites"),
        ("CGROUP_V2", "unknown", "prerequisites"),
    ],
)
def test_prelaunch_refusal(key: str, reason: str, *, value: str | bool | None) -> None:
    """An old valid request cannot bypass the worker's own observations."""
    facts = _facts() | {key: value}
    if value == "unknown":
        assert not any(f.status == "failed" for f in assess(facts)), (
            "Doctor already refused"
        )
    with (
        mock.patch.object(host, "identities", return_value=()),
        mock.patch.object(creation, "current_worker", return_value=_worker()),
        mock.patch.object(creation, "host_readings", return_value=facts) as probe,
        mock.patch.object(creation.cuprum.Pipeline, "run") as run,
        pytest.raises(WorkerPolicyError, match=reason),
    ):
        asyncio.run(creation.create(_request(), PRIVATE))
    probe.assert_awaited_once()
    run.assert_not_called()


def test_replaced_tool() -> None:
    """Replacing a selected executable after its version probe blocks launch."""
    with (
        mock.patch.object(
            host, "identities", side_effect=[("original",), ("changed",)]
        ),
        mock.patch.object(creation, "current_worker", return_value=_worker()),
        mock.patch.object(creation, "host_readings", return_value=_facts()),
        mock.patch.object(creation.cuprum.Pipeline, "run") as run,
        pytest.raises(WorkerPolicyError, match="inputs changed"),
    ):
        asyncio.run(creation.create(_request(), PRIVATE))
    run.assert_not_called()


def test_inspection_errors() -> None:
    """Discovery failures remain distinct from policy refusals."""
    with (
        mock.patch.object(creation.pwd, "getpwuid", side_effect=KeyError),
        pytest.raises(WorkerInspectionError, match="account"),
    ):
        creation.current_worker()
    with (
        mock.patch.object(worker_tools.shutil, "which", side_effect=OSError),
        pytest.raises(WorkerInspectionError, match="executables"),
    ):
        worker_tools.identities(1000, _worker().search_path)
    with (
        mock.patch.object(host, "identities", return_value=()),
        pytest.raises(WorkerInspectionError, match="host"),
    ):
        asyncio.run(
            host.probe_and_revalidate(
                _request(), _worker(), mock.AsyncMock(side_effect=OSError)
            )
        )


_RELEASES = {
    "kind": "kind v0.32.0{} go1.26.3 linux/amd64",
    "helm": "v4.1.1{}+g5123004",
    "kubectl": "Client Version: v1.36.2{}\nKustomize Version: v5.8.1",
    "podman": "podman version 5.8.2{}",
}


def _versions(candidate: str | None = None) -> Readings:
    """Parse fresh outputs without retaining any prefilled tool version.

    Returns
    -------
    Readings
        A normal toolchain with an optional single pre-release substitution.
    """
    readings = _facts()
    for program, text in _RELEASES.items():
        del readings[program.upper() + "_VERSION"]
        output = text.format("-alpha.0" if candidate == program else "")
        readings.update(commands._version(program, output))
    return readings


@pytest.mark.parametrize("program", _RELEASES)
def test_admission_release(program: str) -> None:
    """Admit qualified output and reject pre-releases with the same core."""
    assert admit("preview", _versions(), "linux/amd64") == _request(), "Release lost"
    result = admit("preview", _versions(program), "linux/amd64")
    assert isinstance(result, Failure), "Pre-release matched a candidate pin"
    assert result.exit == Exit.HOST_PREREQUISITE, "Wrong refusal"
    assert program.upper() + "_VERSION_UNAVAILABLE" in result.message, "Missing finding"


@pytest.mark.parametrize("program", _RELEASES)
def test_worker_release(program: str) -> None:
    """An approved request cannot authorize a substituted pre-release."""
    worker = _worker()
    probe = mock.AsyncMock(side_effect=[_versions(), _versions(program)])
    with mock.patch.object(host, "identities", return_value=()):
        asyncio.run(host.probe_and_revalidate(_request(), worker, probe))
        with pytest.raises(WorkerPolicyError, match="prerequisites"):
            asyncio.run(host.probe_and_revalidate(_request(), worker, probe))
    assert probe.await_count == 2, "Worker reused the submission readings"


@pytest.mark.parametrize("home", ["relative", "/home/../alice", "/home/a:b"])
def test_home(home: str) -> None:
    """Refuse ambiguous home directories before computing the search path."""
    with pytest.raises(WorkerPolicyError):
        worker_environment(dc.replace(_ACCOUNT, home=home))


def test_changed_search() -> None:
    """A changed search path cannot even begin executable selection."""
    worker = dc.replace(_worker(), search_path="/untrusted")
    with (
        mock.patch.object(host, "identities", side_effect=AssertionError),
        pytest.raises(WorkerPolicyError, match="worker environment"),
    ):
        asyncio.run(host.probe_and_revalidate(_request(), worker, mock.AsyncMock()))


def test_changed_environment() -> None:
    """Revalidate the live mapping after the asynchronous probe."""
    worker = _worker()
    live = dict(worker.environment)
    worker = dc.replace(worker, environment=live)

    async def probe(_observed: Worker) -> dict[str, typ.Any]:
        """Change only the environment during observation.

        Returns
        -------
        dict
            Otherwise qualifying readings.
        """
        await asyncio.sleep(0)
        live["PATH"] = "/foreign"
        return _facts()

    with (
        mock.patch.object(host, "identities", return_value=()),
        pytest.raises(WorkerPolicyError, match="worker environment"),
    ):
        asyncio.run(host.probe_and_revalidate(_request(), worker, probe))


def test_changed_request() -> None:
    """Refuse a different frozen identity even with stable tools."""
    original = _request()
    changed = dc.replace(original, environment_id="other")
    with (
        mock.patch.object(host, "identities", return_value=()),
        mock.patch.object(host, "_reconstruct", return_value=original),
        pytest.raises(WorkerPolicyError, match="inputs changed"),
    ):
        asyncio.run(host.probe_and_revalidate(changed, _worker(), mock.AsyncMock()))


@pytest.mark.parametrize("platform", ["unsupported", "linux/arm64"])
def test_other_platform(platform: str) -> None:
    """Reject unsupported workers even with matching release evidence."""
    worker = dc.replace(_worker(), platform=platform)
    probe = mock.AsyncMock(return_value=_facts())
    with (
        mock.patch.object(host, "identities", return_value=()),
        pytest.raises(WorkerPolicyError, match="platform"),
    ):
        asyncio.run(host.probe_and_revalidate(_request(), worker, probe))


@pytest.mark.parametrize(
    ("machine", "platform"), [("x86_64", "linux/amd64"), ("aarch64", "unsupported")]
)
def test_machine(machine: str, platform: str) -> None:
    """Distinguish a supported worker from an unknown machine."""
    account = mock.Mock(pw_name="alice", pw_dir="/home/alice")
    with (
        mock.patch.object(os, "uname", return_value=mock.Mock(machine=machine)),
        mock.patch.object(os, "geteuid", return_value=1000),
        mock.patch.object(creation.pwd, "getpwuid", return_value=account),
    ):
        assert creation.current_worker().platform == platform, "Wrong platform"


def test_foreign_tool(tmp_path: Path) -> None:
    """An otherwise private executable owned by another user is untrusted."""
    tool = tmp_path / "kind"
    tool.touch(mode=0o700)
    info = mock.Mock(st_uid=2000, st_mode=tool.stat().st_mode)
    with mock.patch.object(type(tool), "lstat", return_value=info):
        assert not worker_tools.trusted(tool, 1000), "Foreign tool admitted"


def test_worker_preflight() -> None:
    """The standalone installed preflight must refuse a stale worker path."""
    worker = dc.replace(_worker(), search_path="/changed")
    with (
        mock.patch.object(creation, "current_worker", return_value=worker),
        pytest.raises(WorkerPolicyError, match="worker environment"),
    ):
        asyncio.run(creation.check_worker(_request()))
