"""Profile resolution, persistence and recovery on real private files.

Exercise Profiles with FileProfiles to check policy, precedence and
persistence across edits and concurrent writers.
"""

import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import strategies as st

from khufu.adapters import profiles as storage
from khufu.adapters.profiles import FileProfiles
from khufu.application.profiles import Profiles
from khufu.domain.profiles import (
    ConflictError,
    InvalidProfileError,
    MissingProfileError,
    resolve,
)
from khufu.ports.profiles import IndeterminateWriteError, UnsafeStorageError
from khufu.profile_host import profile_root
from tests.profile_failures import refuse_directory_sync


def test_provenance() -> None:
    """A lower layer may fill in holes without overriding an explicit choice."""
    result = resolve(
        flags={"cpu": 4}, environment={"cpu": 3}, profile={"memory_mib": 100}
    )
    assert result["cpu"] == {"value": 4, "source": "flags"}, "Explicit choice lost"
    assert result["memory_mib"]["source"] == "profile", "Profile value lost"
    assert result["delivery"]["source"] == "defaults", "Missing default"


@given(
    st.lists(
        st.dictionaries(
            st.sampled_from(["cpu", "memory_mib", "disk_mib"]), st.integers(1, 100)
        ),
        min_size=5,
        max_size=5,
    )
)
def test_priority(layers: list[dict[str, int]]) -> None:
    """Compare sparse per-field precedence with an independent reverse overlay."""
    order = ("flags", "environment", "profile", "workspace", "application")
    expected = {"delivery": {"value": "stdout", "source": "defaults"}}
    for source, layer in reversed(list(zip(order, layers, strict=True))):
        for key, value in layer.items():
            expected[key] = {"value": value, "source": source}
    assert resolve(**dict(zip(order, layers, strict=True))) == expected, (
        "Wrong winning layer"
    )


@pytest.mark.parametrize("value", [False, 0, -1, 2**31, "credential", None])
def test_shadowed_values(value: object) -> None:
    """A valid flag cannot make a rejected application layer safe."""
    with pytest.raises(InvalidProfileError):
        resolve(flags={"cpu": 1}, application={"cpu": value})


@pytest.fixture
def profiles(tmp_path: Path) -> Profiles:
    """Use only the private temporary config root.

    Returns
    -------
    Profiles
    """
    return Profiles(FileProfiles(tmp_path))


def _create_empty(profiles: Profiles, name: str = "local") -> None:
    """Create a named profile with no overrides."""
    profiles.create(name, {})


def _set_cpu(profiles: Profiles, count: int) -> None:
    """Attempt a single CPU budget change on the shared local fixture."""
    profiles.update("local", {"cpu": count})


def test_fresh_host(tmp_path: Path, profiles: Profiles) -> None:
    """Reads without selection never create files or choose a saved profile."""
    assert profile_root({"HOME": str(tmp_path)}) == tmp_path / ".config", (
        "Wrong fallback"
    )
    assert profile_root({"XDG_CONFIG_HOME": str(tmp_path)}) == tmp_path, (
        "Wrong XDG root"
    )
    before = profiles.get()
    assert profiles.names() == (), "Unexpected initial record"
    assert not list(tmp_path.iterdir()), "Read initialized storage"
    profiles.create("episodic", {"cpu": 2})
    assert profiles.get() == before, "Implicit profile selection"
    root = tmp_path / "khufu"
    assert root.stat().st_mode & 0o777 == 0o700, "Public directory"
    assert (root / "profiles.json").stat().st_mode & 0o777 == 0o600, "Public file"


def test_changes(profiles: Profiles) -> None:
    """A sparse patch or delete preserves the unrelated consumer."""
    profiles.create("ghillie", {"delivery": "file"})
    _create_empty(profiles, "episodic")
    profiles.update("ghillie", {"deadline_seconds": 300})
    assert profiles.names() == ("episodic", "ghillie"), "Unstable ordering"
    assert profiles.get("ghillie")["delivery"]["value"] == "file", (
        "Patch cleared preference"
    )
    profiles.delete("episodic")
    with pytest.raises(MissingProfileError):
        profiles.get("episodic")
    with pytest.raises(InvalidProfileError):
        profiles.update("ghillie", {})
    assert profiles.names() == ("ghillie",), "Delete affected another record"


def test_writers(profiles: Profiles) -> None:
    """Serialize two creators of one name and preserve independent patches."""
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = [pool.submit(profiles.create, "shared", {}) for _ in range(2)]
        errors = [future.exception() for future in results]
        assert errors.count(None) == 1, "Exactly one creator must win"
        assert any(isinstance(error, ConflictError) for error in errors), (
            "ConflictError lost"
        )
        changes = [
            pool.submit(profiles.update, "shared", {key: 2})
            for key in ("cpu", "disk_mib")
        ]
        for change in changes:
            change.result()
    assert set(profiles.get("shared")) == {"cpu", "disk_mib", "delivery"}, "Patch lost"


@pytest.mark.parametrize(
    "name", ["../a", "-x", "sk-canary", "x" * 33, "https://user:pass@host"]
)
def test_name_refusal(name: str, profiles: Profiles) -> None:
    """Reject invalid public identifiers before storage."""
    with pytest.raises(InvalidProfileError):
        profiles.create(name, {})


@pytest.mark.parametrize("field", ["delivery", "password", "platform_lock"])
def test_rejected_fields(field: str, profiles: Profiles, tmp_path: Path) -> None:
    """No plaintext canary reaches persistence or the exception message."""
    canary = os.urandom(16).hex()
    with pytest.raises(InvalidProfileError) as caught:
        profiles.create("local", {field: canary})
    assert canary not in str(caught.value), "Exception revealed input"
    assert not list(tmp_path.iterdir()), "Invalid fields reached storage"


def test_byte_limit(
    profiles: Profiles, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The accepted document reloads while one extra encoded byte is refused."""
    profiles.create("local", {"cpu": 1})
    path = tmp_path / "khufu/profiles.json"
    monkeypatch.setattr(storage, "_LIMIT", path.stat().st_size)
    _set_cpu(profiles, 2)
    saved = path.read_bytes()
    assert profiles.get("local")["cpu"]["value"] == 2, "Boundary read failed"
    with pytest.raises(UnsafeStorageError):
        _set_cpu(profiles, 10)
    assert path.read_bytes() == saved, "Overflow replaced old document"
    path.write_bytes(saved + b" ")
    with pytest.raises(UnsafeStorageError):
        profiles.names()


@pytest.mark.parametrize(
    "record",
    [
        b"not-json",
        b"\xff",
        b'{"version":1}',
        b'{"version":1,"profiles":{},"unexpected":{}}',
        b'{"version":true,"profiles":{}}',
        b"[]",
        b'{"version":2,"profiles":{}}',
        b'{"version":1,"profiles":{},"profiles":{}}',
        b'{"version":1,"profiles":[]}',
        b'{"version":1,"profiles":{"a":1}}',
        b'{"version":1,"profiles":{"a":{"token":"unsafe"}}}',
    ],
)
def test_invalid_document(record: bytes, profiles: Profiles, tmp_path: Path) -> None:
    """Never silently repair or overwrite invalid storage."""
    _create_empty(profiles)
    path = tmp_path / "khufu/profiles.json"
    path.write_bytes(record)
    with pytest.raises(UnsafeStorageError):
        _create_empty(profiles, "other")
    assert path.read_bytes() == record, "Malformed document overwritten"


@pytest.mark.parametrize("kind", ["file", "directory", "fifo", "mode", "hardlink"])
def test_unsafe_storage(kind: str, profiles: Profiles, tmp_path: Path) -> None:
    """Refuse path substitutions and special files without touching a sentinel."""
    sentinel = tmp_path / "sentinel"
    document = b'{"version":1,"profiles":{"episodic":{"cpu":2}}}'
    sentinel.write_bytes(document)
    sentinel.chmod(0o600)
    root = tmp_path / "khufu"
    if kind == "directory":
        root.symlink_to(tmp_path)
    else:
        root.mkdir(mode=0o700)
        path = root / "profiles.json"
        if kind == "fifo":
            os.mkfifo(path, 0o600)
        elif kind == "file":
            path.symlink_to(sentinel)
        elif kind == "hardlink":
            path.hardlink_to(sentinel)
        else:
            path.write_bytes(document)
            path.chmod(0o644)
    with pytest.raises(UnsafeStorageError):
        _create_empty(profiles)
    assert sentinel.read_bytes() == document, "Sentinel changed"


@pytest.mark.parametrize("index", range(6))
def test_equal_values(index: int) -> None:
    """Equal values still carry the highest supplied provenance."""
    order = ("flags", "environment", "profile", "workspace", "application", "defaults")
    layers = {source: {"delivery": "stdout"} for source in order[index:-1]}
    assert resolve(**layers)["delivery"]["source"] == order[index], "Wrong priority"


def test_reject_unknown_layer() -> None:
    """A caller cannot rewrite packaged defaults."""
    with pytest.raises(InvalidProfileError):
        resolve(defaults={"cpu": 1})


@pytest.mark.parametrize(
    "failure", ["collision", "write", "replace", "sync", "interrupt"]
)
def test_failed_publication(
    failure: str, profiles: Profiles, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Refuse collisions and clean up only owned unpublished files."""
    _create_empty(profiles)
    root = tmp_path / "khufu"
    path = root / "profiles.json"
    previous = path.read_bytes()
    sentinel = root / (".profiles-" + "00" * 16)
    sentinel.write_bytes(b"untouched")

    def refuse(*_args: object, **_kwargs: object) -> None:
        """Simulate a system failure or an interrupted write.

        Raises
        ------
        KeyboardInterrupt
            Interruption during sync.
        OSError
            Failed publication.
        """
        if failure == "interrupt":
            raise KeyboardInterrupt
        raise OSError

    match failure:
        case "write":
            original = os.fdopen

            def fail_write(fd: int, mode: str, *, closefd: bool = True) -> object:
                """Inject an error at the first unpublished write.

                Returns
                -------
                object
                    The real file with a failing writer.
                """
                stream = original(fd, mode, closefd=closefd)
                if mode == "wb":
                    monkeypatch.setattr(stream, "write", refuse)
                return stream

            monkeypatch.setattr(os, "fdopen", fail_write)
        case "collision":
            profiles = Profiles(FileProfiles(tmp_path, nonce=bytes))
        case _:
            monkeypatch.setattr(
                os, "replace" if failure == "replace" else "fsync", refuse
            )
    with pytest.raises(KeyboardInterrupt if failure == "interrupt" else OSError):
        _set_cpu(profiles, 2)
    assert path.read_bytes() == previous, "Failed write published"
    assert sentinel.read_bytes() == b"untouched", "Collision lost"
    assert set(root.iterdir()) == {path, sentinel}, "Temporary file leaked"


@pytest.mark.parametrize("replaced", [True, False])
def test_lost_ownership(
    profiles: Profiles,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    *,
    replaced: bool,
) -> None:
    """A changed staging entry is neither published nor cleaned up by us."""
    _create_empty(profiles)
    path = tmp_path / "khufu" / (".profiles-" + "00" * 16)
    profiles = Profiles(FileProfiles(tmp_path, nonce=bytes))

    def substitute(_fd: int) -> None:
        """Remove the staging entry while the descriptor remains open."""
        path.unlink()
        if replaced:
            path.write_bytes(b"sentinel")

    monkeypatch.setattr(os, "fsync", substitute)
    with pytest.raises(UnsafeStorageError):
        _set_cpu(profiles, 2)
    assert "cpu" not in profiles.get("local"), "Published unexpected bytes"
    if replaced:
        assert path.read_bytes() == b"sentinel", "Foreign file removed"


def test_directory_sync(
    profiles: Profiles, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Reconcile the visible new value after indeterminate directory durability."""
    _create_empty(profiles)
    with monkeypatch.context() as patch:
        refuse_directory_sync(patch, tmp_path)
        with pytest.raises(IndeterminateWriteError):
            _set_cpu(profiles, 2)
    assert profiles.get("local")["cpu"]["value"] == 2, "Replacement lost"
    _set_cpu(profiles, 3)
    assert profiles.get("local")["cpu"]["value"] == 3, "Retry failed"


def test_reject_foreign_owner(
    profiles: Profiles, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Refuse storage owned by another user even when its permissions are private."""
    _create_empty(profiles)
    uid = os.geteuid()
    monkeypatch.setattr(os, "geteuid", lambda: uid + 1)
    with pytest.raises(UnsafeStorageError):
        profiles.names()


def test_refuse_relative_root() -> None:
    """An explicit relative configuration root is unsafe."""
    with pytest.raises(UnsafeStorageError):
        FileProfiles(Path("relative")).read()


def test_detached_snapshot(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Only an explicit transaction publishes changes across store instances."""
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    store = FileProfiles(tmp_path)
    store.change(lambda records: records.update({"local": {"cpu": 4}}))
    snapshot = store.read()
    snapshot["local"]["cpu"] = 10
    reopened = FileProfiles(profile_root(os.environ))
    assert reopened.read()["local"]["cpu"] == 4, "Detached edit reached storage"


def test_invalid_profile_retains_only_setting_names() -> None:
    """Expose a domain identifier without adopting a transport path."""
    assert InvalidProfileError("cpu").setting == "cpu", "Known key lost"
    assert InvalidProfileError("unrecognized").setting is None, "Unknown key exposed"


@pytest.mark.parametrize("operation", ["update", "delete"])
def test_missing_edit(profiles: Profiles, operation: str) -> None:
    """A missing target must never create or remove a record."""
    profiles.create("existing", {})
    before = profiles.names()
    if operation == "update":
        with pytest.raises(MissingProfileError):
            profiles.update("absent", {"cpu": 2})
    else:
        with pytest.raises(MissingProfileError):
            profiles.delete("absent")
    assert profiles.names() == before, "Failed edit changed the inventory"


def test_injected_home_only(tmp_path: Path) -> None:
    """A missing or relative XDG setting must respect the injected home."""
    env = {"HOME": str(tmp_path), "XDG_CONFIG_HOME": "relative"}
    assert profile_root(env) == tmp_path / ".config", "Ambient home won"
    for invalid in ({}, {"HOME": "relative"}):
        with pytest.raises(UnsafeStorageError):
            profile_root(invalid)
