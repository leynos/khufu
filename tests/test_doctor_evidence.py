"""Exercise Linux doctor observations with controlled kernel and engine data.

Test host_files and command decoding with path fixtures and CmdMox.
"""

import asyncio
import os
from pathlib import Path
from unittest import mock

import pytest
from cmd_mox import CmdMox
from hypothesis import example, given
from hypothesis import strategies as st

from khufu.adapters import doctor, host_session
from khufu.adapters import host_files as files
from khufu.adapters.commands import host, probes


@given(st.integers(0, 2**33), st.integers(0, 2**33))
@example(1, 2**32 - 2)
@example(1, 2**32 - 1)
def test_owned_range(start: int, count: int) -> None:
    """An owned range cannot reach the reserved all-ones identifier."""
    expected = True if min(start, count) > 0 and start + count < 2**32 else "invalid"
    result = files.subordinate(f"me:{start}:{count}", {"me"})
    assert result == expected, "Wrong subordinate ID boundary"


@given(
    st.lists(
        st.tuples(st.integers(0, 9999), st.integers(0, 9999)), min_size=1, max_size=8
    )
)
def test_ancestor_capacity(levels: list[tuple[int, int]]) -> None:
    """Capacity must respect the tightest ancestor and saturate at zero."""
    capacity = 4096
    for limit, used in levels:
        data = {"pids.max": str(limit), "pids.current": str(used)}
        with mock.patch.object(files, "read", side_effect=lambda p, d=data: d[p.name]):
            remaining = files._remaining(Path("/unused"), capacity)
        assert remaining is not None, "Lost valid limit"
        capacity = remaining
    expected = min(4096, *(max(limit - used, 0) for limit, used in levels))
    assert capacity == expected, "Wrong effective free slots"


@pytest.mark.parametrize(("used", "expected"), [("3", 7), ("10", 0), (None, None)])
def test_mounted_limit(tmp_path: Path, used: str | None, expected: int | None) -> None:
    """A namespace can place the process directly at a constrained mount."""
    (tmp_path / "pids.max").touch()
    with (
        mock.patch.object(files, "_BASE", tmp_path),
        mock.patch.object(
            files,
            "read",
            side_effect=lambda p: {
                "pid_max": "4096",
                "cgroup": "0::/",
                "pids.max": "10",
                "pids.current": used,
            }[p.name],
        ),
    ):
        assert files._capacity() == expected, "Skipped mounted root"


@pytest.mark.parametrize(
    ("flags", "state", "active"),
    [
        ("0003", "up", True),
        ("0002", "up", False),
        ("0201", "up", False),
        ("0001", "down", False),
        ("bad!", "up", False),
    ],
)
def test_network(flags: str, state: str, *, active: bool) -> None:
    """Reject disabled, rejected, malformed or disconnected routes."""
    data = {
        "route": f"header\neth0 00000000 00000000 {flags} 0 0 1 00000000",
        "operstate": state,
    }
    with mock.patch.object(files, "read", side_effect=lambda p: data.get(p.name)):
        assert files._kernel()["NETWORK"] is active, "Unusable routing observation"


@pytest.mark.parametrize("enabled", [False, True])
def test_linux_metadata(tmp_path: Path, *, enabled: bool) -> None:
    """Local identity, XDG storage and kernel counters retain separate readings."""
    uid = os.geteuid()
    data = {
        "passwd": f"me:x:{uid}:",
        "subuid": "me:1:10",
        "subgid": f"{uid}:10:10",
        "ip_forward": str(int(enabled)),
        "max_user_instances": "1",
        "max_user_watches": "2",
        "max_queued_events": "abc",
        "mountinfo": "0 /sys/fs/cgroup rw - cgroup2 x"
        if enabled
        else "0 /sys/fs/cgroup rw - cgroup x",
        "cgroup.controllers": "cpu memory pids" if enabled else "memory pids",
        "route": "header\neth0 12341234",
    }
    (tmp_path / "me").touch()
    env = {"XDG_RUNTIME_DIR": str(tmp_path)}
    with (
        mock.patch.object(files, "read", side_effect=lambda p: data.get(p.name)),
        mock.patch.object(files, "_LINGER", tmp_path),
    ):
        result = files.local(uid, tmp_path, env)
    for name in ("SUBUID", "SUBGID", "LINGERING", "XDG_RUNTIME"):
        assert result[name] is True, name
    for name in ("IP_FORWARD", "CGROUP_V2", "DELEGATED_CONTROLLERS"):
        assert result[name] is enabled, name
    space = result["DISK_RUNTIME"]
    assert isinstance(space, int), "Missing capacity"
    assert space > 0, "Missing disk headroom"
    assert "DISK_CACHE" not in result, "Invalid cache counted"
    assert result["NETWORK"] is False, "Non-default route accepted"
    assert result["INOTIFY_MAX_USER_INSTANCES"] == 1, "Missing instances"
    assert result["INOTIFY_MAX_USER_WATCHES"] == 2, "Missing watches"
    assert result["INOTIFY_MAX_QUEUED_EVENTS"] is None, "Malformed queue size"


def test_real_deadline() -> None:
    """Exercise cancellation by the actual deadline around a stalled command."""
    command = probes(os.geteuid())[0]

    async def stalled(**_kwargs: object) -> None:
        """Wait longer than the shortened test deadline."""
        await asyncio.sleep(2)
        pytest.fail("The deadline did not cancel the stalled command")

    with (
        mock.patch.object(
            type(command), "run", new=mock.AsyncMock(side_effect=stalled)
        ),
        mock.patch.object(host, "_TIMEOUT", 0.01),
    ):
        assert not asyncio.run(host._observe(command)), "Late output accepted"


@pytest.mark.parametrize(
    "reply", ["t -1", "t 18446744073709551616", "10s", "UserStopDelayUSec=10s"]
)
def test_delay(reply: str) -> None:
    """Only an unsigned login manager D-Bus value supplies an effective delay."""
    assert not host._delay(reply), "Malformed manager reply"
    unlimited = host._delay("t 18446744073709551615")
    assert unlimited["STOP_DELAY"] == "infinity", "Lost infinity"


def test_engine_ambiguity(tmp_path: Path) -> None:
    """Reject connection files, drop-ins and malformed local configuration."""
    config = tmp_path / "containers"
    config.mkdir()
    env = {"XDG_CONFIG_HOME": str(tmp_path)}
    assert doctor.local_engine(tmp_path, env, ()) is True, "Clean config"
    for filename in (
        "podman-connections.json",
        "containers.conf.d",
        "containers.rootless.d",
    ):
        extra = config / filename
        extra.mkdir()
        assert doctor.local_engine(tmp_path, env, ()) is None, "Ambiguous setting"
        extra.rmdir()
    source = config / "containers.rootless.conf"
    source.write_text("[engine]\nremote=true", encoding="utf-8")
    assert doctor.local_engine(tmp_path, {}, (config,)) is False, "Remote missed"
    source.write_text("[engine", encoding="utf-8")
    assert doctor.local_engine(tmp_path, env, ()) is None, "Malformed settings"
    source.unlink()
    source.mkdir()
    assert doctor.local_engine(tmp_path, env, ()) is None, "Unreadable settings"


def test_foreign_session(tmp_path: Path) -> None:
    """Reject alternate runtime roots and injected user bus addresses."""
    env = {"DBUS_SESSION_BUS_ADDRESS": "unix:path=other"}
    assert not host_session.existing_session(42, Path("/run/user/42"), env), (
        "Foreign bus"
    )
    assert not host_session.existing_session(42, tmp_path, {}), "Foreign runtime"


def test_controller_lookup_error(tmp_path: Path) -> None:
    """An inaccessible controller cannot masquerade as an unlimited root."""
    controller = tmp_path / "pids.max"
    controller.symlink_to(controller)
    with (
        mock.patch.object(files, "_BASE", tmp_path),
        mock.patch.object(
            files,
            "read",
            side_effect=lambda p: {"pid_max": "4096", "cgroup": "0::/"}[p.name],
        ),
    ):
        assert files._capacity() is None, "Lookup failure exposed host PID limit"


@pytest.mark.parametrize("interface", ["..", "../outside", "/absolute"])
def test_foreign_interface(interface: str) -> None:
    """Reject interface path traversal before reading the link state."""
    route = f"{interface} 00000000 00000000 0001 0 0 1 00000000"
    with mock.patch.object(files, "read", return_value="up") as read:
        assert not files._active_route(route), "Non-interface path accepted"
    read.assert_not_called()


def test_private_runtime_without_session(tmp_path: Path) -> None:
    """An owned directory alone cannot authorize session or Podman probes."""
    env = {"HOME": str(tmp_path), "XDG_RUNTIME_DIR": str(tmp_path), "PATH": ""}
    evidence = doctor.collect(os.geteuid(), env)
    assert evidence.readings["XDG_RUNTIME"] is True, "Fixture must be usable"
    assert not evidence.session, "Runtime path treated as a live session"
    assert evidence.active_store is not True, "Uninitialized engine admitted"
    assert not doctor.permitted(evidence), "Executable admitted on empty path"
    evidence.available.update({"podman", "kind"})
    assert doctor.permitted(evidence) == {"kind"}, "Uninitialized engine permitted"
    assert not list(tmp_path.iterdir()), "Observation initialized a store"


@pytest.mark.parametrize(
    ("sockets", "process", "expected"),
    [
        (set(), "systemd-logind", set()),
        ({"bus"}, "unrelated", set()),
        ({"bus", "private"}, "unrelated", {"systemctl"}),
        ({"bus"}, "systemd-logind", {"loginctl", "busctl"}),
        ({"bus", "private"}, "systemd-logind", {"systemctl", "loginctl", "busctl"}),
    ],
)
def test_session_admission(sockets: set[str], process: str, expected: set[str]) -> None:
    """Existing sockets and live process identity gate independent tool groups."""

    class RuntimePath(Path):
        """Model socket metadata without contacting the user's actual bus."""

        def is_socket(self, *, follow_symlinks: bool = True) -> bool:
            """Inspect only the synthetic socket inventory.

            Returns
            -------
            bool
                True for a published fixture socket.
            """
            return follow_symlinks and self.name in sockets

    runtime = RuntimePath("/run/user/42")
    assert (runtime / "bus").is_socket() == ("bus" in sockets), "Bus fixture mismatch"
    evidence = {
        Path(
            "/sys/fs/cgroup/system.slice/systemd-logind.service/cgroup.procs"
        ): "invalid 99",
        Path("/proc/99/comm"): process,
    }
    with mock.patch.object(host_session, "read", side_effect=evidence.get):
        allowed = host_session.existing_session(42, runtime, {})
        redirected = host_session.existing_session(
            42, runtime, {"DBUS_SYSTEM_BUS_ADDRESS": "other"}
        )
    assert allowed == expected, "Wrong session probes admitted"
    assert redirected == expected & {"systemctl"}, "Redirected system bus admitted"


@pytest.mark.parametrize("mode", [0o720, 0o702, 0o700])
@pytest.mark.parametrize("private", [True, False])
def test_mode(tmp_path: Path, mode: int, *, private: bool) -> None:
    """Reject write access by unrelated accounts even for public roots."""
    tmp_path.chmod(mode)
    expected = True if mode == 0o700 else "unsafe"
    assert files.directory(tmp_path, os.geteuid(), private=private) == expected, (
        "Unsafe write"
    )


@pytest.mark.parametrize("extra", [0, 1])
def test_probe_overflow(extra: int, monkeypatch: pytest.MonkeyPatch) -> None:
    """Never accept a valid version extracted from a truncated response."""
    command = next(c for c in probes(1000) if c.program == "kind")
    monkeypatch.setattr(host, "_MAX_OUTPUT", 128)
    output = "kind v0.32.0\n".ljust(host._MAX_OUTPUT + extra, "x")
    with CmdMox() as mox:
        mox.mock("kind").with_args("version").returns(stdout=output)
        mox.replay()
        observed = asyncio.run(host._observe(command))
    assert observed == ({} if extra else {"KIND_VERSION": "0.32.0"}), (
        "Overflow accepted"
    )


def test_explicit_uid() -> None:
    """Reject a different account even when it matches the process owner."""
    uid = os.geteuid()
    with pytest.raises(ValueError, match="Unexpected doctor command"):
        asyncio.run(host.query(probes(uid), uid=uid + 1, admitted=dict(os.environ)))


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
