"""Profile commands through the shared parser and response writer."""

import io
import json
import os
import secrets
import typing as typ
from pathlib import Path
from unittest import mock

import pytest
from pytest_bdd import given, scenarios, then, when

from khufu import console
from khufu.adapters.profiles import FileProfiles
from khufu.application.profiles import Profiles
from khufu.cli.descriptors import COMMANDS
from khufu.cli.profiles import effective
from khufu.cli.protocol import Invocation, invoke
from khufu.cli.registry import build_app, parse_request
from khufu.ports.profiles import IndeterminateWriteError, UnsafeStorageError
from tests.profile_failures import refuse_directory_sync

if typ.TYPE_CHECKING:
    from syrupy.assertion import SnapshotAssertion


@pytest.fixture(autouse=True)
def isolate(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Keep the caller's profile and preferences out of every test."""
    for key in tuple(os.environ):
        if key.startswith("KHUFU_"):
            monkeypatch.delenv(key)
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))


def _preferences(patch: pytest.MonkeyPatch, **settings: str) -> None:
    """Supply only test-specific host overrides."""
    for key, value in settings.items():
        patch.setenv(f"KHUFU_{key.upper()}", value)


def _command(*args: str, expected: int = 0, canary: str = "") -> dict:
    """Check one machine response.

    Returns
    -------
    dict
        The decoded envelope.
    """
    return _machine("profile", *args, expected=expected, canary=canary)


def _machine(*args: str, expected: int = 0, canary: str = "") -> dict:
    """Check machine output for profile commands and inventory queries.

    Returns
    -------
    dict
        A bounded envelope on the expected stream.
    """
    out, err = io.StringIO(), io.StringIO()
    status = invoke(list(args), console.dispatch, stdout=out, stderr=err)
    if canary and canary in out.getvalue() + err.getvalue():
        pytest.fail("Credential reached console output")
    assert status == expected, "Unexpected command exit"
    response, other = (err, out) if expected else (out, err)
    assert not other.getvalue(), "Mixed streams"
    assert len(response.getvalue().encode()) <= 65536, "Oversized response"
    return json.loads(response.getvalue())


def test_default(snapshot: SnapshotAssertion, tmp_path: Path) -> None:
    """Check the default-only result without initializing host storage."""
    result = _command("get")["result"]
    assert result["settings"]["delivery"]["source"] == "defaults", "Wrong default"
    assert result == snapshot, "Default profile contract changed"
    assert not list(tmp_path.iterdir()), "Get created storage"


scenarios("features/profiles.feature")


@given("an Episodic profile with two CPUs")
def episodic() -> None:
    """Save a baseline for subsequent invocations."""
    _command("create", "episodic", "--cpu", "2")


@when("the environment requests three CPUs and a flag requests four")
def override(monkeypatch: pytest.MonkeyPatch) -> None:
    """Inspect an explicit selection despite a conflicting environment."""
    _preferences(monkeypatch, profile="missing", cpu="3")
    result = _command("get", "episodic", "--cpu", "4")["result"]
    assert result["settings"]["cpu"] == {"source": "flags", "value": 4}, "Flag lost"


@then("removing each override restores the previous layer")
def restore(monkeypatch: pytest.MonkeyPatch) -> None:
    """Scope selection and settings to each request."""
    _command("get", expected=4)
    _preferences(monkeypatch, profile="episodic")
    for source, value in (("environment", 3), ("profile", 2)):
        setting = _command("get")["result"]["settings"]["cpu"]
        assert setting == {"source": source, "value": value}, "Override persisted"
        monkeypatch.delenv("KHUFU_CPU", raising=False)


@when("Ghillie changes its deadline")
def ghillie() -> None:
    """Patch one setting independently."""
    _command("create", "ghillie", "--delivery", "file")
    _command("update", "ghillie", "--deadline-seconds", "300")


@then("both names are listed and removing Episodic preserves Ghillie")
def inspect_profiles() -> None:
    """Require two distinct pages and reject stale continuations."""
    args = ("list", "--limit", "1")
    first = _command(*args)
    continuation = (*args, "--cursor", first["next_cursor"])
    last = _command(*continuation)
    assert first["result"]["items"] == ["episodic"], "Wrong first page"
    assert last["result"]["items"] == ["ghillie"], "Wrong second page"
    assert last["next_cursor"] is None, "Unexpected continuation"
    _command("delete", "episodic")
    _command(*continuation, expected=5)
    settings = _command("get", "ghillie")["result"]["settings"]
    assert settings["delivery"]["value"] == "file", "Patch cleared delivery"
    assert settings["deadline_seconds"]["value"] == 300, "Deadline lost"


@given("a generated credential", target_fixture="canary")
def credential() -> str:
    """Generate an ephemeral witness.

    Returns
    -------
    str
        A fresh value for one invocation.
    """
    return secrets.token_hex(18)


@when("the credential is offered as a delivery setting")
def refuse(canary: str) -> None:
    """Verify both streams before inspecting other assertions."""
    _command("create", "local", "--delivery", canary, expected=2, canary=canary)


@then("no profile file exists")
def no_files(tmp_path: Path) -> None:
    """Even temporary files must be absent."""
    assert Path(os.environ["XDG_CONFIG_HOME"]) == tmp_path, "Wrong store"
    assert not list(tmp_path.iterdir()), "Rejected input reached storage"


@pytest.mark.parametrize(
    "argv",
    [
        "plan create --app episodic --suite smoke",
        "plan create --app ghillie --suite smoke",
        "run create --plan plan_7e4c",
    ],
)
def test_selection(argv: str, tmp_path: Path) -> None:
    """Use the parsed request without starting a job."""
    app = build_app()
    profiles = Profiles(FileProfiles(tmp_path))
    profiles.create("local", {"disk_mib": 100})
    profiles.create("host", {"disk_mib": 200})
    env = {"KHUFU_PROFILE": "host", "KHUFU_MEMORY_MIB": "512"}
    for suffix, disk in (([], 200), (["--profile", "local"], 100)):
        request = parse_request(app, [*argv.split(), *suffix])
        assert ("profile" in request.values) == bool(suffix), "Implicit selector"
        settings = effective(request, profiles, env)["settings"]
        assert settings["disk_mib"]["value"] == disk, "Wrong selected profile"
        assert settings["memory_mib"]["source"] == "environment", "Override lost"


def test_invalid_requests(monkeypatch: pytest.MonkeyPatch) -> None:
    """Reject invalid pages, updates and environment values."""
    _command("list", "--cursor", "unknown", expected=2)
    _command("list", "--limit", "201", expected=2)
    _command("create", "local")
    _command("create", "local", expected=5)
    _command("update", "local", expected=2)
    _preferences(monkeypatch, cpu="unknown")
    error = _command("get", "--cpu", "1", expected=2)["error"]
    assert error["field"] == "/cpu", "Environment error lost its location"


def test_bad_storage(tmp_path: Path) -> None:
    """Storage errors never include user settings."""
    _command("create", "local")
    canary = secrets.token_hex(24)
    (tmp_path / "khufu/profiles.json").write_text(canary, encoding="utf-8")
    _command("get", "local", expected=6, canary=canary)


def test_uncertain_write(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Classify a failed directory sync and reopen instead of blindly retrying."""
    refuse_directory_sync(monkeypatch, tmp_path)
    _command("create", "local", expected=10)
    assert _command("get", "local")["result"]["profile"] == "local", "Lost write"


@pytest.mark.parametrize("detail", [(), ("--detail",)])
def test_large_context(tmp_path: Path, detail: tuple[str, ...]) -> None:
    """Page the real 76,026-byte store without dropping command metadata."""
    names = tuple(f"p{index:031d}" for index in range(2000))
    FileProfiles(tmp_path).change(
        lambda records: records.update({name: {} for name in names})
    )
    assert (tmp_path / "khufu/profiles.json").stat().st_size == 76026, (
        "Wrong store size"
    )
    args = ["agent-context", *detail, "--limit", "200"]
    cursor = []
    commands, profiles = [], []
    for _ in range(12):
        body = _machine(*args, *cursor)
        commands.extend(item["name"] for item in body["result"]["commands"])
        profiles.extend(body["result"]["profiles"])
        if not body["truncated"]:
            break
        cursor = ["--cursor", body["next_cursor"]]
    else:
        pytest.fail("Inventory did not terminate")
    assert cursor, "Missing continuation"
    expected = [" ".join(item.path) for item in COMMANDS]
    assert commands == expected, "Command metadata lost"
    assert tuple(profiles) == names, "Profile names lost"


def _terminal(*extra: str) -> list[str]:
    """Run the actual writer on a Linux pseudo-terminal.

    Returns
    -------
    list[str]
        Lines observed on the terminal master.
    """
    master, slave = os.openpty()
    err = io.StringIO()
    try:
        with os.fdopen(slave, "w") as out:
            assert out.isatty(), "Terminal required"
            argv = ["profile", "list", "--limit", "1", *extra]
            status = invoke(argv, console.dispatch, stdout=out, stderr=err)
            assert status == 0, "List failed"
            assert not err.getvalue(), "Unexpected diagnostic"
            os.set_blocking(master, False)
            return os.read(master, 4096).decode().splitlines()
    finally:
        os.close(master)


def test_terminal_page() -> None:
    """Show only the selected names and cursor on an interactive stream."""
    assert _terminal() == ["No profiles."], "Unclear empty listing"
    _command("create", "episodic")
    _command("create", "ghillie")
    name, continuation = _terminal()
    assert name == "episodic", "Selected public name absent"
    assert continuation.startswith("--cursor v1."), "Missing continuation"
    assert _terminal(*continuation.split()) == ["ghillie"], "Wrong final page"


@pytest.mark.parametrize(
    ("flag", "value", "pointer"),
    [
        ("--cpu", "0", "/cpu"),
        ("--memory-mib", "zero", "/memory_mib"),
        ("--disk-mib", "2147483648", "/disk_mib"),
        ("--deadline-seconds", "0", "/deadline_seconds"),
        ("--delivery", "bogus", "/delivery"),
    ],
)
def test_bad_field(flag: str, value: str, pointer: str) -> None:
    """Only allowlisted setting names may appear in error locations."""
    error = _command("get", flag, value, expected=2)["error"]
    assert error["field"] == pointer, "Wrong profile field"
    assert error["received"] is None, "Reflected input"


@pytest.mark.parametrize(
    "args", [("update", "absent", "--cpu", "2"), ("delete", "absent")]
)
def test_absent_edit(tmp_path: Path, args: tuple[str, ...]) -> None:
    """Failed edits on a fresh host must leave no configuration directory."""
    error = _command(*args, expected=4)["error"]
    assert error["code"] == "PROFILE_MISSING", "Wrong missing target diagnostic"
    assert not list(tmp_path.iterdir()), "Absent edit created storage"


def test_invalid_inventory(tmp_path: Path) -> None:
    """Inspection refuses invalid storage without changing or disclosing it."""
    _command("create", "local")
    path = tmp_path / "khufu/profiles.json"
    original = secrets.token_hex(12)
    path.write_text(original, encoding="utf-8")
    error = _machine("agent-context", expected=6, canary=original)["error"]
    assert error["code"] == "CONTEXT_INVENTORY_UNAVAILABLE", "Wrong context diagnostic"
    assert path.read_text(encoding="utf-8") == original, "Inspection changed storage"


def test_existing_profile_reads_preserve_storage(tmp_path: Path) -> None:
    """Every read path keeps the same snapshot bytes, inode and write time."""
    _command("create", "episodic", "--cpu", "2")
    path = tmp_path / "khufu/profiles.json"
    original = path.read_bytes()
    before = path.stat()
    for tokens, key, expected in (
        (("profile", "get", "episodic"), "profile", "episodic"),
        (("profile", "list"), "items", ["episodic"]),
        (("agent-context", "--limit", "200"), "profiles", ["episodic"]),
    ):
        result = _machine(*tokens)["result"]
        assert result[key] == expected, "Read did not see the saved name"
        after = path.stat()
        assert path.read_bytes() == original, "Read changed existing bytes"
        assert after.st_ino == before.st_ino, "Read replaced existing snapshot"
        assert after.st_mtime_ns == before.st_mtime_ns, "Read touched modification time"


@pytest.mark.parametrize(
    ("fault", "private", "public", "expected"),
    [
        (UnsafeStorageError, "PROFILE_UNSAFE", "PROFILE_STORAGE", 6),
        (OSError, "PROFILE_IO", "PROFILE_STORAGE", 6),
        (IndeterminateWriteError, "PROFILE_UNCERTAIN", "PROFILE_UNCERTAIN", 10),
    ],
)
def test_private_storage_diagnostics(
    fault: type[Exception], private: str, public: str, expected: int
) -> None:
    """Report one fixed classification even if the private observer fails."""
    canary = secrets.token_hex(16)
    callback = mock.Mock(side_effect=RuntimeError(canary))
    context = Invocation(console.dispatch, report_error=callback)
    out, err = io.StringIO(), io.StringIO()
    with mock.patch.object(FileProfiles, "change", side_effect=fault(canary)):
        status = invoke(["profile", "create", "local"], context, stdout=out, stderr=err)
    assert status == expected, "Observer replaced storage exit"
    assert not out.getvalue(), "Failure polluted stdout"
    raw = err.getvalue()
    assert canary not in raw, "Leaked private fault"
    assert json.loads(raw)["error"]["code"] == public, "Changed public diagnostic"
    callback.assert_called_once_with(private, "profile.create", "storage")


def test_private_inventory_diagnostic(tmp_path: Path) -> None:
    """Corrupt inventory never leaks the private classification or file data."""
    _command("create", "local")
    path = tmp_path / "khufu/profiles.json"
    marker = secrets.token_hex(16)
    path.write_text(marker, encoding="utf-8")
    reporter = mock.Mock()
    operation = Invocation(console.dispatch, report_error=reporter)
    out, err = io.StringIO(), io.StringIO()
    status = invoke(["agent-context"], operation, stdout=out, stderr=err)
    reporter.assert_called_once_with("PROFILE_UNSAFE", "agent-context", "storage")
    assert status == 6, "Wrong inventory status"
    assert not out.getvalue(), "Inventory failure published a result"
    raw = err.getvalue()
    assert marker not in raw, "Leaked profile bytes"
    assert str(tmp_path) not in raw, "Leaked storage data"
    assert "PROFILE_UNSAFE" not in raw, "Leaked private classification"
    code = json.loads(raw)["error"]["code"]
    assert code == "CONTEXT_INVENTORY_UNAVAILABLE", "Inventory misclassified"
