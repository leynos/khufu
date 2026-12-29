"""Exercise rootless admission without starting an engine or loading modules.

Check doctor admission using temporary stores and simulated sessions.
"""

import os
import typing as typ

if typ.TYPE_CHECKING:
    from pathlib import Path
from unittest import mock

import pytest

from khufu.adapters import doctor, host_storage
from khufu.adapters import host_files as files
from khufu.domain.preflight import assess


def _warm_tools(*, locality: bool | None, active: bool | None) -> set[str]:
    """Qualify the engine with an otherwise usable runtime and storage driver.

    Returns
    -------
    set[str]
        Commands remaining after host admission.
    """
    source = doctor.Evidence(
        1000,
        {"XDG_RUNTIME": True, "PODMAN_LOCAL": locality, "STORAGE": True},
        set(),
        active_store=active,
        available={"podman", "kind"},
    )
    return doctor.permitted(source)


@pytest.mark.parametrize("selector", ["CONTAINER_HOST", "CONTAINER_CONNECTION"])
def test_empty_selector(tmp_path: Path, selector: str) -> None:
    """An empty but present remote selector blocks even a warm store."""
    locality = doctor.local_engine(tmp_path, {selector: ""}, ())
    assert locality is False, "Empty selector admitted"
    assert _warm_tools(locality=locality, active=True) == {"kind"}, (
        "Remote engine admitted"
    )


@pytest.mark.parametrize(
    ("driver", "code", "severity"),
    [
        ("journald", "LOG_DRIVER_TAIL_RISK", "warning"),
        ("k8s-file", "LOG_DRIVER_OK", "passed"),
        ("json-file", "LOG_DRIVER_OK", "passed"),
    ],
)
def test_log_hazard(driver: str, code: str, severity: str) -> None:
    """An unreliable tail warrants guidance without blocking the journal."""
    finding = next(
        f for f in assess({"LOG_DRIVER": driver}) if f.code.startswith("LOG_DRIVER")
    )
    assert finding.code == code, "Incorrect driver classification"
    assert finding.status == severity, "Incorrect severity"
    assert "k8s-file" in finding.remedy, "Missing kind remediation"


def test_unreadable_link() -> None:
    """Unknown link state differs from a known inactive default route."""
    route = "eth0 00000000 00000000 0001 0 0 1 00000000"
    data = {"route": f"header\n{route}"}
    with mock.patch.object(files, "read", side_effect=lambda p: data.get(p.name)):
        assert files._kernel()["NETWORK"] is None, "Unreadable link classified down"
        data["route"] += "\n" + route.replace("eth0", "eth1")
        with mock.patch.object(
            files,
            "read",
            side_effect=lambda p: "up" if p.parent.name == "eth1" else data.get(p.name),
        ):
            assert files._kernel()["NETWORK"] is True, "Known good route ignored"


def test_packet_filters(tmp_path: Path) -> None:
    """The running kernel can combine built-in, loaded, missing and unknown support."""
    flags = """CONFIG_IP_NF_IPTABLES=y
CONFIG_IP6_NF_IPTABLES=m
# CONFIG_IP_NF_NAT is not set"""
    (tmp_path / "ip6_tables").mkdir()
    result = files.packet_filters(flags, tmp_path, tmp_path)
    assert result["IP_TABLES"] == "built-in", "Built-in support lost"
    assert result["IP6_TABLES"] == "loaded", "Loaded module missed"
    assert result["IPTABLE_NAT"] == "missing", "Disabled option ignored"
    assert result["IP6TABLE_NAT"] is None, "Absent evidence treated as failure"
    (tmp_path / "ip6_tables").rmdir()
    module = tmp_path / "kernel/net/ipv6/netfilter/ip6_tables.ko.xz"
    module.parent.mkdir(parents=True)
    module.touch()
    states = files.packet_filters(flags, tmp_path, tmp_path)
    assert states["IP6_TABLES"] == "unloaded", "Module on disk treated as active"
    failures = {f.code for f in assess(states) if f.status == "failed"}
    required = {
        "IP6_TABLES_UNLOADED",
        "IPTABLE_NAT_MISSING",
        "IP6TABLE_NAT_UNAVAILABLE",
    }
    assert required <= failures, "Incomplete packet filter diagnosis"
    with mock.patch.object(files.Path, "stat", side_effect=PermissionError):
        hidden = files.packet_filters(flags, tmp_path, tmp_path)
    assert hidden["IP6_TABLES"] is None, "Inaccessible module reported unloaded"
    module.unlink()
    unknown = files.packet_filters(flags, tmp_path, tmp_path)
    assert unknown["IP6_TABLES"] is None, "Invented module"


@pytest.mark.parametrize(
    "selector", ["CONTAINERS_STORAGE_CONF", "STORAGE_DRIVER", "STORAGE_OPTS"]
)
def test_store_overrides(tmp_path: Path, selector: str) -> None:
    """A default database says nothing about an alternate store."""
    store = doctor.active_store(tmp_path, tmp_path, 1000, {selector: ""})
    assert store is None, "Probe admitted"
    assert not host_storage.default_storage(tmp_path, {selector: ""}, ()), "Override"


def test_storage_configuration(tmp_path: Path) -> None:
    """Reject alternate graph roots and unreadable overrides before any launch."""
    config = tmp_path / "storage.conf"
    custom = tmp_path / ".config/containers/storage.conf"
    custom.parent.mkdir(parents=True)
    custom.touch()
    assert not host_storage.default_storage(tmp_path, {}, ()), "Custom storage ignored"
    custom.unlink()
    config.write_text('[storage]\ndriver="overlay"\n', encoding="utf-8")
    assert host_storage.default_storage(tmp_path, {}, (tmp_path,)), "Default rejected"
    config.write_text('[storage]\nrootless_storage_path="/other"\n', encoding="utf-8")
    assert not host_storage.default_storage(tmp_path, {}, (tmp_path,)), "Other"
    config.write_text('[storage]\ngraphroot="/other"', encoding="utf-8")
    assert not host_storage.default_storage(tmp_path, {}, (tmp_path,)), "Graph root"
    config.write_text("invalid", encoding="utf-8")
    assert not host_storage.default_storage(tmp_path, {}, (tmp_path,)), "Unknown"
    config.unlink()
    config.mkdir()
    assert host_storage.default_storage(tmp_path, {}, (tmp_path,)) is None, "Unreadable"


def test_pause_identity(tmp_path: Path) -> None:
    """A different process, UID mapping or executable cannot satisfy pause evidence."""
    uid = os.geteuid()
    exe = tmp_path / "catatonit"
    exe.touch()
    (tmp_path / "exe").symlink_to(exe)
    (tmp_path / "uid_map").write_text(f"0 {uid} 1\n", encoding="ascii")
    cmd = tmp_path / "cmdline"
    cmd.write_bytes(b"catatonit\x00-P\x00")
    assert host_storage.pause_identity(tmp_path, uid, exe), "Pause fixture rejected"
    cmd.write_bytes(b"catatonit\x00other\x00")
    assert not host_storage.pause_identity(tmp_path, uid, exe), "Wrong command"
    cmd.write_bytes(b"catatonit\x00-P\x00")
    assert not host_storage.pause_identity(tmp_path, uid, cmd), "Wrong executable"
    (tmp_path / "uid_map").write_text("0 10 5", encoding="ascii")
    assert not host_storage.pause_identity(tmp_path, uid, exe), "Wrong mapping"


def test_redirected_data(tmp_path: Path) -> None:
    """A relative root or redirected store must not authorize Podman."""
    env = {"XDG_DATA_HOME": "relative"}
    assert doctor.active_store(tmp_path, tmp_path, 1000, env) is None, "Relative root"
    root = tmp_path / "containers"
    root.mkdir()
    (root / "storage").symlink_to(tmp_path)
    env["XDG_DATA_HOME"] = str(tmp_path)
    assert doctor.active_store(tmp_path, tmp_path, 1000, env) is None, "Redirected root"


def test_engine_injected_settings(tmp_path: Path) -> None:
    """A configuration can redirect the engine without a process override."""
    config = tmp_path / "containers.conf"
    config.write_text('[engine]\nenv=["CONTAINER_HOST="]', encoding="utf-8")
    assert doctor.local_engine(tmp_path, {}, (tmp_path,)) is None, (
        "Injected environment"
    )


def test_store(tmp_path: Path) -> None:
    """A cold home stays empty and uninitialized."""
    state_seen = host_storage.store_state(
        tmp_path, tmp_path, os.geteuid(), host_storage.PausePaths()
    )
    assert state_seen is False, "Uninitialized engine probed"
    assert not list(tmp_path.iterdir()), "Created runtime state"


@pytest.mark.parametrize("scope", ["system", "user"])
@pytest.mark.parametrize(
    "directory",
    ["containers.rootless.conf.d", "containers.rootless.d", "storage.conf.d"],
)
def test_warm_override(tmp_path: Path, scope: str, directory: str) -> None:
    """A competing configuration must revoke otherwise valid admission."""
    system = tmp_path / "system"
    user = tmp_path / ".config/containers"
    root = system if scope == "system" else user

    def allowed() -> set[str]:
        """Run both admission checks with all remaining store facts verified.

        Returns
        -------
        set[str]
            Permitted executables.
        """
        local = doctor.local_engine(tmp_path, {}, (system,))
        active = host_storage.default_storage(tmp_path, {}, (system,))
        return _warm_tools(locality=local, active=active)

    assert "podman" in allowed(), "Control was cold"
    override = root / directory / "override.conf"
    override.parent.mkdir(parents=True)
    data = (
        '[storage]\nrootless_storage_path="/other"'
        if directory.startswith("storage")
        else "[engine]\nremote=true"
    )
    override.write_text(data, encoding="utf-8")
    assert allowed() == {"kind"}, "Override admitted"


@pytest.mark.parametrize(
    ("problem", "code"),
    [
        (FileNotFoundError, "LINGERING_DISABLED"),
        (PermissionError, "LINGERING_UNAVAILABLE"),
    ],
)
def test_linger_metadata(tmp_path: Path, problem: type[OSError], code: str) -> None:
    """Only conclusive absence supports the disabled diagnosis."""
    with (
        mock.patch.object(files, "_accounts", return_value={"operator"}),
        mock.patch.object(files, "read", return_value=None),
        mock.patch.object(files, "_kernel", return_value={}),
        mock.patch.object(files, "_xdg", return_value={}),
        mock.patch.object(files, "_cgroups", return_value={}),
        mock.patch.object(files.Path, "stat", side_effect=problem),
    ):
        result = files.local(1000, tmp_path, {})
    findings = {item.code for item in assess(result)}
    assert code in findings, "Incorrect lingering advice"


@pytest.mark.parametrize(
    ("runtime", "active"), [(True, False), (True, None), (False, None)]
)
def test_passive_logging(tmp_path: Path, *, runtime: bool, active: bool | None) -> None:
    """Retain local configuration without inspecting an unverified store."""
    config = tmp_path / ".config/containers"
    config.mkdir(parents=True)
    (config / "containers.conf").write_text(
        '[containers]\nlog_driver="journald"', encoding="utf-8"
    )
    with (
        mock.patch.object(doctor, "_ROOTS", ()),
        mock.patch.object(doctor, "local", return_value={"XDG_RUNTIME": runtime}),
        mock.patch.object(doctor, "active_store", return_value=active),
        mock.patch.object(doctor.shutil, "which", return_value="/usr/bin/tool"),
        mock.patch.object(doctor.host_engine, "graph_driver") as graph,
    ):
        evidence = doctor.collect(1000, {"HOME": str(tmp_path)})
    assert evidence.readings["PODMAN_LOCAL"] is True, "Unexpected connection"
    codes = {item.code for item in assess(evidence.readings)}
    assert "LOG_DRIVER_TAIL_RISK" in codes, "Explicit logging lost"
    assert "podman" in evidence.available, "Missing executable control"
    assert "podman" not in doctor.permitted(evidence), "Unsafe engine launch"
    graph.assert_not_called()
