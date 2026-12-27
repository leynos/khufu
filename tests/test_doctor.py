"""Read-only preflight with real command interception and closed findings."""

import asyncio
import io
import json
import os
import typing as typ
from pathlib import Path
from unittest import mock

import pytest
from cmd_mox import CmdMox
from hypothesis import given
from hypothesis import strategies as st

from khufu import console
from khufu.adapters import doctor, host_files, host_storage
from khufu.adapters.commands import ClusterTarget, host, namespace_query, probes
from khufu.adapters.host_files import directory, subordinate
from khufu.application.doctor import diagnose
from khufu.cli.protocol import invoke
from khufu.domain.preflight import assess
from khufu.schemas.envelope import Success

if typ.TYPE_CHECKING:
    from syrupy.assertion import SnapshotAssertion

    from khufu.domain.preflight import Readings


VECTORS = (
    ("podman", ("--version",), "podman version 5.4.0"),
    ("kind", ("version",), "kind v0.29.0 go1.24 linux/amd64"),
    (
        "kubectl",
        ("version", "--client"),
        "Client Version: v1.36.2\nKustomize Version: v5.8.1",
    ),
    ("helm", ("version", "--short"), "v3.18.1+gabc"),
    ("systemctl", ("--user", "show", "--property=SystemState"), "SystemState=degraded"),
    ("loginctl", ("show-user", str(os.geteuid()), "-p", "Linger"), "Linger=no"),
    (
        "busctl",
        (
            "--system",
            "--auto-start=no",
            "get-property",
            "org.freedesktop.login1",
            "/org/freedesktop/login1",
            "org.freedesktop.login1.Manager",
            "UserStopDelayUSec",
        ),
        "t 10000000",
    ),
)


def test_probes() -> None:
    """Every allowed invocation must match its independent argv oracle."""
    commands = probes(os.geteuid())
    actual = [(command.program, command.argv) for command in commands]
    assert actual == [(p, args) for p, args, _ in VECTORS], "Unexpected command"
    programs = {p for cmd in commands for p in cmd.project.programs}
    expected = {
        "podman",
        "kind",
        "kubectl",
        "helm",
        "systemctl",
        "loginctl",
        "busctl",
    }
    assert programs == expected, "Unreviewed program"


@pytest.mark.parametrize("exit_code", [0, 7])
def test_invocations(exit_code: int) -> None:
    """Run the entire read-only probe set against CmdMox executable shims."""
    with CmdMox() as mox:
        for program, args, output in VECTORS:
            mox.mock(program).with_args(*args).with_env({
                "KUBECONFIG": "/dev/null"
            }).returns(stdout=output, stderr="private-canary", exit_code=exit_code)
        mox.replay()
        readings = asyncio.run(doctor.query(probes(os.geteuid())))
    if exit_code:
        assert not readings, "Failed command produced an observation"
    else:
        assert readings["KUBECTL_VERSION"] == "1.36.2", "Client version lost"
        assert readings["KIND_VERSION"] == "0.29.0", "kind version lost"
        assert readings["HELM_VERSION"] == "3.18.1", "Helm version lost"
        assert readings["STOP_DELAY"] == "10000000us", "Manager delay lost"
        assert readings["PODMAN_VERSION"] == "5.4.0", "Missing version"
        assert readings["USER_MANAGER"] is True, "Degraded manager is reachable"
        assert readings["LINGERING"] is False, "Wrong guarantee"
        assert "PODMAN_ROOTLESS" not in readings, "Version inferred engine state"
    assert "private-canary" not in repr(readings), "Retained child diagnostic"


@pytest.mark.parametrize("endpoint", ["", "ssh://private-canary"])
def test_rejection(tmp_path: Path, endpoint: str) -> None:
    """A cold or remote CLI request emits one refusal without starting Podman."""
    out, err = io.StringIO(), io.StringIO()
    env = {
        "PATH": os.environ["PATH"],
        "HOME": str(tmp_path),
        "CONTAINER_HOST": endpoint,
    }
    with mock.patch.dict(os.environ, env, clear=True), CmdMox() as mox:
        denied = [
            mox.mock(p).times(0) for p in ("podman", "systemctl", "loginctl", "busctl")
        ]
        for program, args, output in VECTORS[1:4]:
            mox.mock(program).with_args(*args).returns(stdout=output)
        mox.replay()
        status = invoke(["doctor"], console.dispatch, stdout=out, stderr=err)
    assert not any(tool.invocations for tool in denied), "Unsafe invocation"
    assert not list(tmp_path.iterdir()), "Created runtime state"
    assert status == 3, "Missing prerequisite accepted"
    assert not out.getvalue(), "Wrong stream"
    text = err.getvalue()
    assert "private-canary" not in text, "Endpoint was reflected"
    assert len(text.encode()) <= 65536, "Oversized report"
    message = json.loads(text)["error"]["message"]
    codes = {line.partition(" ")[0] for line in message.splitlines()}
    required = {
        "USER_MANAGER_UNAVAILABLE",
        "PODMAN_VERSION_UNAVAILABLE",
        "KIND_VERSION_OBSERVED",
    }
    if endpoint:
        required.add("PODMAN_LOCAL_UNSUPPORTED")
    assert required <= codes, "Wrong cold-start report"


def test_policy() -> None:
    """Missing lingering must never become a hard requirement."""
    findings = assess({"LINGERING": False, "PID_CAPACITY": 0, "ROOTLESS_USER": False})
    by_code = {f.code: f for f in findings}
    assert by_code["LINGERING_DISABLED"].status == "warning", "Changed logout policy"
    assert by_code["ROOTFUL_USER"].status == "failed", "Root accepted"
    assert by_code["PID_CAPACITY_INSUFFICIENT"].status == "failed", "Empty capacity"
    assert all(f.supported and f.remedy for f in findings), "Incomplete remediation"


def test_forbid_context() -> None:
    """A legitimate catalogue query must still be rejected by doctor."""
    other = namespace_query(ClusterTarget("/private/config", "kind-a"), "blocked")
    with pytest.raises(ValueError, match="Unexpected doctor command"):
        asyncio.run(doctor.query((other,)))


@pytest.mark.parametrize("problem", [TimeoutError, FileNotFoundError, PermissionError])
def test_probe_failure(problem: type[Exception]) -> None:
    """A process error must not prevent subsequent independent probes."""
    commands = probes(os.geteuid())
    with mock.patch.object(
        type(commands[0]), "run", side_effect=problem("private-canary")
    ) as run:
        result = asyncio.run(doctor.query(commands))
    assert not result, "Process error became data"
    assert run.call_count == len(VECTORS), "Skipped subsequent probes"


def test_cancel() -> None:
    """Cancellation stops remaining commands without publishing a failure."""
    commands = probes(os.geteuid())
    with (
        mock.patch.object(
            type(commands[0]), "run", side_effect=asyncio.CancelledError
        ) as run,
        pytest.raises(asyncio.CancelledError),
    ):
        asyncio.run(doctor.query(commands))
    run.assert_awaited_once()


def test_malformed() -> None:
    """Never expose arbitrary child output as an observation."""
    with CmdMox() as mox:
        for program, args, _ in VECTORS:
            mox.mock(program).with_args(*args).returns(stdout="private-canary")
        mox.replay()
        result = asyncio.run(doctor.query(probes(os.geteuid())))
    assert not result, "Unrecognized response was accepted"


def test_success(snapshot: SnapshotAssertion) -> None:
    """Observation severity controls the complete host outcome."""
    readings: Readings = {
        check.code.removesuffix("_UNAVAILABLE"): True for check in assess({})
    }
    readings["LINGERING"] = False
    report = diagnose(readings)
    checks = report.findings
    assert sum(c.status == "passed" for c in checks) == len(checks) - 1, "Wrong status"
    outcome = console.response(report)
    assert isinstance(outcome, Success), "Missing lingering refused a request"
    findings = outcome.result["findings"]
    assert isinstance(findings, list), "Missing report"
    warnings = []
    for item in findings:
        match item:
            case {"status": "warning"}:
                warnings.append(item)
    assert warnings == snapshot, "Logout guidance changed"
    assert len(warnings) == 1, "Missing logout warning"


@pytest.mark.parametrize(
    "key",
    [
        "CONTAINER_HOST",
        "CONTAINER_CONNECTION",
        "CONTAINERS_CONF",
        "PODMAN_CONNECTIONS_CONF",
    ],
)
def test_overrides(key: str, tmp_path: Path) -> None:
    """Never attempt an ambiguous connection."""
    assert doctor.local_engine(tmp_path, {key: "other"}, ()) is False, "Override"


def test_directory(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Check absent paths, permission denial and unsafe ownership separately."""
    uid = os.geteuid()
    absent = directory(tmp_path / "absent", uid, private=True)
    assert absent == "missing", "Missing root"
    assert directory(tmp_path, uid + 1, private=True) == "unsafe", "Wrong owner"
    monkeypatch.setattr(os, "access", mock.Mock(return_value=False))
    assert directory(tmp_path, uid, private=True) == "not_writable", "Permission denied"


@given(st.text(max_size=200))
def test_subordinate(text: str) -> None:
    """Malformed inputs cannot leak account names or subordinate-ID records."""
    value = subordinate(text, {"1000"})
    assert value in {True, "missing", "invalid"}, "Raw mapping escaped"
    assert subordinate("1000:100000:65536", {"1000"}) is True, "Missing valid mapping"


def test_capture() -> None:
    """A large stream is drained while retaining only the overflow sentinel."""
    capture = host._Capture()
    text = "p" * 200000
    assert capture.write(text) == len(text), "Partial drain"
    assert capture.tell() == host._MAX_OUTPUT + 1, "Capture bound lost"


def test_remote_configuration(tmp_path: Path) -> None:
    """Configured connections are rejected even without a remote environment."""
    config = tmp_path / "containers"
    config.mkdir()
    (config / "containers.conf").write_text(
        '[engine]\nactive_service="remote"\n', encoding="utf-8"
    )
    remote = doctor.local_engine(tmp_path, {"XDG_CONFIG_HOME": str(tmp_path)}, ())
    assert remote is False, "Configured remote connection accepted"


@pytest.mark.parametrize(
    "name", ["DISK_STATE", "PID_CAPACITY", "INOTIFY_MAX_USER_WATCHES"]
)
def test_empty_capacity(name: str) -> None:
    """Zero resource capacity is insufficient before any bundle qualification."""
    findings = assess({name: 0})
    failures = {f.code for f in findings if f.status == "failed"}
    assert name + "_INSUFFICIENT" in failures, "Empty resource accepted"


@pytest.mark.parametrize("uid", [-1, False, "--help"])
def test_user_query(uid: int) -> None:
    """No loginctl option or negative UID can occupy the identity slot."""
    with pytest.raises(ValueError, match="numeric user"):
        probes(uid)


def test_bad_allocations() -> None:
    """Distinguish unreadable mappings from malformed entries for this user."""
    assert subordinate(None, {"1000"}) is None, "Invented a range"
    for entry in ("0:1", "100:0", "100:x", "4294967295:2", "7" * 30 + ":1"):
        result = subordinate(f"1000:{entry}", {"1000"})
        assert result == "invalid", "Mapping accepted"
        findings = {f.code: f.status for f in assess({"SUBUID": result})}
        assert findings["SUBUID_INVALID"] == "failed", "Malformed range permitted"


def test_unreadable_directory(tmp_path: Path) -> None:
    """Report vanished directories and failed capacity reads without test writes."""
    assert directory(Path("relative"), 1, private=True) == "missing", "Relative root"
    with mock.patch.object(Path, "lstat", side_effect=PermissionError):
        assert directory(tmp_path, 1, private=False) is None, "Invented permissions"
    with mock.patch.object(os, "statvfs", side_effect=OSError):
        assert host_files._space(tmp_path) is None, "Invented disk capacity"


@pytest.mark.parametrize("location", ["1:cpu:/old", "0:://outside", "0::/../up"])
def test_foreign_hierarchy(location: str) -> None:
    """Never use the host ceiling as a substitute for a valid unified hierarchy."""
    with mock.patch.object(host_files, "read", side_effect=["1024", location]):
        assert host_files._capacity() is None, "Untrusted cgroup path"


@pytest.mark.parametrize(("used", "expected"), [(None, None), ("99", 0), ("6", 4)])
def test_nested_capacity(used: str | None, expected: int | None) -> None:
    """An unavailable child count invalidates the apparent parent capacity."""
    inputs = ["1024", "0::/user/child", "max", "10", used]
    with mock.patch.object(host_files, "read", side_effect=inputs):
        assert host_files._capacity() == expected, "Incorrect delegated headroom"


def test_stale_pause(tmp_path: Path) -> None:
    """Differentiate an unrelated live PID from a vanished process."""
    state = tmp_path / "libpod/tmp"
    state.mkdir(parents=True)
    state.parent.chmod(0o700)
    (state / "alive").touch()
    store = tmp_path / "containers/storage"
    store.mkdir(parents=True)
    (store / "db.sql").touch()
    pid = state / "pause.pid"
    pid.write_text("42", encoding="ascii")
    proc = tmp_path / "42"
    proc.mkdir()
    binary = tmp_path / "catatonit"
    binary.touch()
    (proc / "exe").touch()
    selection = host_storage.PausePaths(tmp_path, binary)
    observed = host_storage.store_state(store, tmp_path, os.geteuid(), selection)
    assert observed is False, "Recycled PID accepted"
    pid.write_text("43", encoding="ascii")
    missing = host_storage.store_state(store, tmp_path, os.geteuid(), selection)
    assert missing is None, "Vanished process accepted"


def test_warm_selection() -> None:
    """Run the permitted command and prove its observation reaches policy."""
    readings: Readings = {"XDG_RUNTIME": True, "PODMAN_LOCAL": True, "STORAGE": True}
    source = doctor.Evidence(
        os.geteuid(),
        readings,
        {"loginctl"},
        active_store=True,
        available={"podman", "loginctl", "kind"},
    )
    with CmdMox() as mox:
        denied = [mox.mock("loginctl").times(0)]
        mox.mock("podman").with_args("--version").returns(stdout=VECTORS[0][2])
        mox.mock("kind").with_args("version").returns(stdout=VECTORS[1][2])
        mox.replay()
        report = diagnose(doctor.inspect_host(source))
    assert not any(tool.invocations for tool in denied), "Unsafe process launched"
    codes = {item.code: item.observed for item in report.findings}
    assert codes["KIND_VERSION_OBSERVED"] == "0.29.0", "Permitted observation lost"
    assert codes["PODMAN_VERSION_OBSERVED"] == "5.4.0", "Client version lost"
    assert codes["PODMAN_STORE_OK"] == "True", "Store observation lost"


def test_hidden_parent(tmp_path: Path) -> None:
    """Withhold XDG and store findings when the parent denies traversal."""
    runtime = tmp_path / "runtime"
    runtime.mkdir(mode=0o700)
    uid = os.geteuid()
    assert directory(runtime, uid, private=True) is True, "Invalid runtime fixture"
    with (
        mock.patch.object(os, "stat", side_effect=PermissionError),
        mock.patch.object(os, "lstat", side_effect=PermissionError),
    ):
        observed = directory(runtime, uid, private=True)
        store = host_storage.store_state(
            tmp_path, runtime, uid, host_storage.PausePaths()
        )
    assert observed is None, "Inaccessible directory reported missing"
    assert store is None, "Unreadable store reported inactive"


@pytest.mark.parametrize(
    "suffix",
    ["-alpha.0", "-rc.1+gabc", "-dev", "+", "+gabc..xyz", "+gabc/xyz"],
)
def test_unqualified_version(suffix: str) -> None:
    """Never project a pre-release or malformed build as a stable release."""
    sample = f"kind v0.32.0{suffix} go1.26.3 linux/amd64"
    assert not host._version("kind", sample), "Unqualified version became stable"


def test_build_metadata() -> None:
    """A stable release can carry valid build metadata without leaking it."""
    observed = host._version("helm", "v4.1.1+g5123004.build-2")
    assert observed == {"HELM_VERSION": "4.1.1"}, "Build metadata changed the pin"
