"""Check read-only XDG resolution for doctor and rootless Podman probes.

Use private home and working directories to distinguish the defaults inspected
by host_files from ambiguous engine selectors rejected by host_storage.
"""

import os
import typing as typ
from unittest import mock

import pytest

from khufu.adapters import doctor, host_engine, host_files, host_storage
from khufu.domain.preflight import Unmet

if typ.TYPE_CHECKING:
    from pathlib import Path


@pytest.fixture
def home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Keep plausible decoys in a working directory outside the home.

    Returns
    -------
    Path
        An empty, absolute home directory.
    """
    (tmp_path / "decoy/containers/storage").mkdir(parents=True)
    (tmp_path / "decoy/containers/containers.conf").write_text(
        '[containers]\nlog_driver="journald"', encoding="utf-8"
    )
    monkeypatch.chdir(tmp_path)
    root = tmp_path / "home"
    root.mkdir()
    return root


@pytest.mark.parametrize(
    ("key", "suffix"), [("STATE", ".local/state"), ("CACHE", ".cache")]
)
@pytest.mark.parametrize("selector", [None, "", "decoy"])
def test_home_default(home: Path, key: str, suffix: str, selector: str | None) -> None:
    """Observe missing, usable and replaced defaults without creating or caching."""
    env = {} if selector is None else {f"XDG_{key}_HOME": selector}
    path = home / suffix
    uid = os.geteuid()
    state, disk = f"XDG_{key}", f"DISK_{key}"
    before = host_files._xdg(uid, home, env)
    assert before[state] == Unmet.MISSING, "Working directory admitted"
    assert not list(home.iterdir()), "Created an implicit directory"
    path.mkdir(parents=True)
    valid = host_files._xdg(uid, home, env)
    assert valid[state] is True, "Usable home default rejected"
    assert isinstance(valid[disk], int), "Free space missing"
    path.rmdir()
    path.symlink_to(home)
    stale = host_files._xdg(uid, home, env)
    assert stale[state] == Unmet.UNSAFE, "Redirected default accepted"
    assert disk not in stale, "Stale capacity retained"


@pytest.mark.parametrize("key", ["STATE", "CACHE"])
def test_explicit_root(home: Path, key: str) -> None:
    """An absolute selector wins even when only the fallback exists."""
    for suffix in (".local/state", ".cache"):
        (home / suffix).mkdir(parents=True)
    path = home / "selected"
    env = {f"XDG_{key}_HOME": str(path)}
    before = host_files._xdg(os.geteuid(), home, env)
    assert before[f"XDG_{key}"] == Unmet.MISSING, "Explicit selector ignored"
    path.mkdir()
    after = host_files._xdg(os.geteuid(), home, env)
    assert after[f"XDG_{key}"] is True, "Explicit selector rejected"


@pytest.mark.parametrize("selector", ["", "decoy"])
def test_strict_runtime(home: Path, selector: str) -> None:
    """Never infer an active runtime from a relative or empty path."""
    result = host_files._xdg(os.geteuid(), home, {"XDG_RUNTIME_DIR": selector})
    assert result["XDG_RUNTIME"] == Unmet.MISSING, "Ambiguous runtime accepted"


@pytest.mark.parametrize("selection", ["unset", "empty", "absolute"])
def test_store_selection(home: Path, selection: str) -> None:
    """Storage admission and passive metadata must inspect the same store."""
    explicit = home / "selected"
    root = explicit if selection == "absolute" else home / ".local/share"
    expected = root / "containers/storage"
    env = (
        {}
        if selection == "unset"
        else {"XDG_DATA_HOME": str(explicit) if selection == "absolute" else ""}
    )
    with mock.patch.object(host_storage, "default_storage", return_value=True):
        selected = host_storage._store_path(home, env)
    assert selected == expected, "Wrong store admitted"
    with mock.patch.object(host_engine, "_storage", return_value=True) as storage:
        host_engine.observe(home, home, env, ())
    storage.assert_called_once_with(expected)
    assert not list(home.iterdir()), "Created a default store"


def test_relative_config(home: Path) -> None:
    """Never take local configuration evidence from the working directory."""
    env = {"XDG_CONFIG_HOME": "decoy"}
    assert doctor.local_engine(home, env, ()) is None, "Ambiguous engine admitted"
    assert host_storage.default_storage(home, env, ()) is None, "Ambiguous storage"
    assert not host_engine.observe(home, None, env, ()), "Read relative settings"


def test_relative_data(home: Path) -> None:
    """Refuse inspection even if a working-directory data store exists."""
    with mock.patch.object(host_engine, "_storage") as storage:
        result = host_engine.observe(home, home, {"XDG_DATA_HOME": "decoy"}, ())
    storage.assert_not_called()
    assert "STORAGE" not in result, "Relative data root admitted"


def test_stale_data_default(home: Path) -> None:
    """Refuse a redirected default even if it replaced a valid store."""
    env = {"XDG_DATA_HOME": ""}
    store = home / ".local/share/containers/storage"
    store.mkdir(parents=True)
    with mock.patch.object(host_storage, "default_storage", return_value=True):
        assert host_storage._store_path(home, env) == store, "Default store lost"
        store.rmdir()
        store.symlink_to(home.parent / "decoy/containers/storage")
        assert host_storage._store_path(home, env) is None, "Redirected store admitted"
