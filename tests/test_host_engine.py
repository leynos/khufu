"""Prove the passive store evidence path against a private SQLite fixture.

Test host_engine using temporary stores and controlled process readings.
"""

import os
import sqlite3
import typing as typ
from unittest import mock

import pytest

from khufu.adapters import host_engine as engine
from khufu.domain.preflight import systemd_manager

if typ.TYPE_CHECKING:
    from pathlib import Path


def test_existing_store(tmp_path: Path) -> None:
    """Require the matching root and schema without initializing runtime files."""
    db = tmp_path / "db.sql"
    conn = sqlite3.connect(db)
    try:
        conn.execute("CREATE TABLE DBConfig(SchemaVersion,GraphRoot,GraphDriver)")
        conn.execute("INSERT INTO DBConfig VALUES(1,'/other','overlay')")
        conn.commit()
        assert engine.graph_driver(tmp_path) is None, "Wrong database root accepted"
        conn.execute("INSERT INTO DBConfig VALUES(1,?,'overlay')", (str(tmp_path),))
        conn.commit()
    finally:
        conn.close()
    os.utime(db, ns=(1_000_000_000, db.stat().st_mtime_ns))
    assert engine.graph_driver(tmp_path) == "overlay", "Lost driver"
    assert engine.graph_driver(tmp_path) == "overlay", "Repeated read disagreed"
    with mock.patch.object(
        engine, "_snapshot", side_effect=[engine._snapshot(db), None]
    ):
        assert engine.graph_driver(tmp_path) is None, "Lost second observation accepted"
    assert list(tmp_path.iterdir()) == [db], "Unexpected metadata write"
    (tmp_path / "db.sql-wal").touch()
    assert engine.graph_driver(tmp_path) is None, "Concurrent update accepted"


@pytest.mark.parametrize(
    "field",
    [
        "st_dev",
        "st_ino",
        "st_mode",
        "st_nlink",
        "st_uid",
        "st_gid",
        "st_size",
        "st_mtime_ns",
        "st_ctime_ns",
        "st_atime_ns",
    ],
)
def test_store_change(tmp_path: Path, field: str) -> None:
    """Distinguish a passive read from a change in any retained field."""
    db = tmp_path / "db.sql"
    db.touch()
    info = db.stat()
    changed = mock.Mock(spec=os.stat_result)
    for name in os.stat_result.__dict__:
        if name.startswith("st_"):
            setattr(changed, name, getattr(info, name))
    setattr(changed, field, getattr(info, field) + 1)
    before = engine._snapshot(db)
    with (
        mock.patch.object(engine, "present", return_value=False),
        mock.patch.object(type(db), "stat", return_value=changed),
    ):
        after = engine._snapshot(db)
    assert (before == after) == (field == "st_atime_ns"), field


def test_device(tmp_path: Path) -> None:
    """Ignore foreign mounts and withhold contradictory filesystem evidence."""
    dev = tmp_path.stat().st_dev
    pair = f"{os.major(dev)}:{os.minor(dev)}"
    row = f"1 0 {pair} / / rw - ext4 disk rw"
    assert engine.backing(tmp_path, row) == "ext4", "Device missed"
    multiple = row + "\n" + row.replace("ext4", "nfs")
    assert engine.backing(tmp_path, multiple) is None, "Ambiguous mount accepted"


def test_settings(tmp_path: Path) -> None:
    """Apply system, rootless and user settings in documented order."""
    system = tmp_path / "system"
    system.mkdir()
    (system / "containers.conf").write_text(
        '[engine]\ncgroup_manager="systemd"\n[containers]\nlog_driver="k8s-file"',
        encoding="utf-8",
    )
    roots = (system, tmp_path)
    assert engine.settings(roots) == ("k8s-file", "systemd"), "General settings lost"
    (system / "containers.rootless.conf").write_text(
        '[containers]\nlog_driver="journald"\n[engine]\ncgroup_manager="cgroupfs"',
        encoding="utf-8",
    )
    assert engine.settings(roots) == ("journald", "cgroupfs"), (
        "Rootless override ignored"
    )
    (tmp_path / "containers.conf").write_text(
        '[containers]\nlog_driver="json-file"', encoding="utf-8"
    )
    assert engine.settings(roots) == ("json-file", "cgroupfs"), "User setting ignored"


@pytest.mark.parametrize(
    ("setting", "group", "expected"),
    [
        (None, "/podman-pause-123.scope", True),
        ("cgroupfs", "/podman-pause-123.scope", False),
        ("systemd", "/unrelated", None),
    ],
)
def test_manager(setting: str | None, group: str, *, expected: bool | None) -> None:
    """A configuration default does not establish a running scope."""
    assert systemd_manager(setting, group) is expected, "Wrong manager evidence"


def test_observation(tmp_path: Path) -> None:
    """Only verified engine facts reach the public scalar projection."""
    data = {
        "mountinfo": "mounts",
        "pause.pid": "invalid",
        "cgroup": "/podman-pause-1.scope",
    }
    with (
        mock.patch.object(engine, "settings", return_value=("k8s-file", None)),
        mock.patch.object(engine, "graph_driver", return_value="overlay"),
        mock.patch.object(engine, "backing", return_value="ext4"),
        mock.patch.object(
            engine,
            "read",
            side_effect=lambda p: data[p.name],
        ),
    ):
        invalid = engine.observe(tmp_path, tmp_path, {}, ())
        assert invalid.get("PODMAN_ROOTLESS") is None, "Bad PID accepted"
        assert invalid["STORAGE"] is True, "Lost independent storage"
        assert invalid["LOG_DRIVER"] == "k8s-file", "Lost independent logging"
        data["pause.pid"] = "123"
        result = engine.observe(tmp_path, tmp_path, {}, ())
    assert result["PODMAN_ROOTLESS"] is True, "Missing rootless evidence"
    assert result["PODMAN_CGROUP"] is True, "Missing scope evidence"
    assert result["STORAGE"] is True, "Missing storage"
    assert result["LOG_DRIVER"] == "k8s-file", "Log driver lost"
    assert engine.observe(tmp_path, tmp_path, {}, ())["STORAGE"] is None, (
        "Absent store accepted"
    )


def test_ambiguous_settings(tmp_path: Path) -> None:
    """Never infer effective settings from incomplete or ambiguous files."""
    user = tmp_path / "user"
    user.mkdir()
    roots = (tmp_path, user)
    (user / "containers.rootless.conf").touch()
    with pytest.raises(ValueError, match="ambiguous"):
        engine.settings(roots)
    (tmp_path / "containers.conf").mkdir()
    with pytest.raises(ValueError, match="unreadable"):
        engine.settings(roots)


def test_corrupt_database(tmp_path: Path) -> None:
    """A failed SQLite query leaves configuration and process evidence intact."""
    store = tmp_path / ".local/share/containers/storage"
    store.mkdir(parents=True)
    (store / "db.sql").write_bytes(b"invalid database")
    settings = tmp_path / ".config/containers"
    settings.mkdir(parents=True)
    (settings / "containers.conf").write_text(
        '[containers]\nlog_driver="journald"', encoding="utf-8"
    )
    state = tmp_path / "libpod/tmp"
    state.mkdir(parents=True)
    (state / "pause.pid").write_text(str(os.getpid()), encoding="ascii")
    with pytest.raises(sqlite3.DatabaseError):
        engine.graph_driver(store)
    observed = engine.observe(tmp_path, tmp_path, {}, ())
    assert observed["LOG_DRIVER"] == "journald", "Lost valid log setting"
    assert observed["PODMAN_ROOTLESS"] is True, "Lost admitted user"
    assert observed["STORAGE"] is None, "Invented a graph driver"


def test_unreadable_settings(tmp_path: Path) -> None:
    """A settings failure must preserve independently verified storage."""
    with (
        mock.patch.object(engine, "settings", side_effect=PermissionError),
        mock.patch.object(engine, "graph_driver", return_value="overlay"),
        mock.patch.object(engine, "backing", return_value="ext4"),
    ):
        result = engine.observe(tmp_path, tmp_path, {}, ())
    assert result["STORAGE"] is True, "Storage evidence discarded"
    assert result.get("LOG_DRIVER") is None, "Invented a log setting"
    assert result.get("PODMAN_CGROUP") is None, "Invented a manager"
