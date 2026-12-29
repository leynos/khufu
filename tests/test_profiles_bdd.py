"""Profile commands through the shared parser and response writer.

Drive profile commands through the console to verify how Episodic and
Ghillie settings combine with overrides and appear in machine output.
"""

import functools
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
from tests.profile_failures import refuse_directory_sync

if typ.TYPE_CHECKING:
    from syrupy.assertion import SnapshotAssertion


@pytest.fixture
def config(tmp_path: Path) -> dict[str, str]:
    """Supply an isolated mapping shared by the steps of one scenario.

    Returns
    -------
    dict[str,str]
        An explicit per-test profile environment.
    """
    return {"XDG_CONFIG_HOME": str(tmp_path)}


def _command(
    config: dict[str, str], *args: str, expected: int = 0, canary: str = ""
) -> dict:
    """Check one machine response.

    Returns
    -------
    dict
        The decoded envelope.
    """
    return _machine(config, "profile", *args, expected=expected, canary=canary)


def _machine(
    config: dict[str, str], *args: str, expected: int = 0, canary: str = ""
) -> dict:
    """Check machine output for profile commands and inventory queries.

    Returns
    -------
    dict
        A bounded envelope on the expected stream.
    """
    out, err = io.StringIO(), io.StringIO()
    status = invoke(
        list(args),
        functools.partial(console.dispatch, env=config),
        stdout=out,
        stderr=err,
    )
    if canary and canary in out.getvalue() + err.getvalue():
        pytest.fail("Credential reached console output")
    assert status == expected, "Unexpected command exit"
    response, other = (err, out) if expected else (out, err)
    assert not other.getvalue(), "Mixed streams"
    assert len(response.getvalue().encode()) <= 65536, "Oversized response"
    return json.loads(response.getvalue())


def test_default(
    config: dict[str, str], snapshot: SnapshotAssertion, tmp_path: Path
) -> None:
    """Check the default-only result without initializing host storage."""
    result = _command(config, "get")["result"]
    assert result["settings"]["delivery"]["source"] == "defaults", "Wrong default"
    assert result == snapshot, "Default profile contract changed"
    assert not list(tmp_path.iterdir()), "Get created storage"


scenarios("features/profiles.feature")


@given("an Episodic profile with two CPUs")
def episodic(
    config: dict[str, str],
) -> None:
    """Save a baseline for subsequent invocations."""
    _command(config, "create", "episodic", "--cpu", "2")


@when("the environment requests three CPUs and a flag requests four")
def override(config: dict[str, str]) -> None:
    """Inspect an explicit selection despite a conflicting environment."""
    config.update(KHUFU_PROFILE="missing", KHUFU_CPU="3")
    result = _command(config, "get", "episodic", "--cpu", "4")["result"]
    assert result["settings"]["cpu"] == {"source": "flags", "value": 4}, "Flag lost"


@then("removing each override restores the previous layer")
def restore(config: dict[str, str]) -> None:
    """Scope selection and settings to each request."""
    _command(config, "get", expected=4)
    config["KHUFU_PROFILE"] = "episodic"
    for source, value in (("environment", 3), ("profile", 2)):
        setting = _command(config, "get")["result"]["settings"]["cpu"]
        assert setting == {"source": source, "value": value}, "Override persisted"
        config.pop("KHUFU_CPU", None)


@when("Ghillie changes its deadline")
def ghillie(
    config: dict[str, str],
) -> None:
    """Patch one setting independently."""
    _command(config, "create", "ghillie", "--delivery", "file")
    _command(config, "update", "ghillie", "--deadline-seconds", "300")


@then("both names are listed and removing Episodic preserves Ghillie")
def inspect_profiles(
    config: dict[str, str],
) -> None:
    """Require two distinct pages and reject stale continuations."""
    args = ("list", "--limit", "1")
    first = _command(config, *args)
    continuation = (*args, "--cursor", first["next_cursor"])
    last = _command(config, *continuation)
    assert first["result"]["items"] == ["episodic"], "Wrong first page"
    assert last["result"]["items"] == ["ghillie"], "Wrong second page"
    assert last["next_cursor"] is None, "Unexpected continuation"
    _command(config, "delete", "episodic")
    _command(config, *continuation, expected=5)
    settings = _command(config, "get", "ghillie")["result"]["settings"]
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
def refuse(config: dict[str, str], canary: str) -> None:
    """Verify both streams before inspecting other assertions."""
    _command(config, "create", "local", "--delivery", canary, expected=2, canary=canary)


@then("no profile file exists")
def no_files(config: dict[str, str], tmp_path: Path) -> None:
    """Even temporary files must be absent."""
    assert Path(config["XDG_CONFIG_HOME"]) == tmp_path, "Wrong store"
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


def test_invalid_requests(config: dict[str, str]) -> None:
    """Reject invalid pages, updates and environment values."""
    _command(config, "list", "--cursor", "unknown", expected=2)
    _command(config, "list", "--limit", "201", expected=2)
    _command(config, "create", "local")
    _command(config, "create", "local", expected=5)
    _command(config, "update", "local", expected=2)
    config["KHUFU_CPU"] = "unknown"
    error = _command(config, "get", "--cpu", "1", expected=2)["error"]
    assert error["field"] == "/cpu", "Environment error lost its location"


def test_bad_storage(config: dict[str, str], tmp_path: Path) -> None:
    """Storage errors never include user settings."""
    _command(config, "create", "local")
    canary = secrets.token_hex(24)
    (tmp_path / "khufu/profiles.json").write_text(canary, encoding="utf-8")
    _command(config, "get", "local", expected=6, canary=canary)


def test_uncertain_write(
    config: dict[str, str], monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Classify a failed directory sync and reopen instead of blindly retrying."""
    refuse_directory_sync(monkeypatch, tmp_path)
    _command(config, "create", "local", expected=10)
    assert _command(config, "get", "local")["result"]["profile"] == "local", (
        "Lost write"
    )


@pytest.mark.parametrize("detail", [(), ("--detail",)])
def test_large_context(
    config: dict[str, str], tmp_path: Path, detail: tuple[str, ...]
) -> None:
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
        body = _machine(config, *args, *cursor)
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


def _terminal(config: dict[str, str], *extra: str) -> list[str]:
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
            status = invoke(
                argv,
                functools.partial(console.dispatch, env=config),
                stdout=out,
                stderr=err,
            )
            assert status == 0, "List failed"
            assert not err.getvalue(), "Unexpected diagnostic"
            os.set_blocking(master, False)
            return os.read(master, 4096).decode().splitlines()
    finally:
        os.close(master)


def test_terminal_page(
    config: dict[str, str],
) -> None:
    """Show only the selected names and cursor on an interactive stream."""
    assert _terminal(
        config,
    ) == ["No profiles."], "Unclear empty listing"
    _command(config, "create", "episodic")
    _command(config, "create", "ghillie")
    name, continuation = _terminal(
        config,
    )
    assert name == "episodic", "Selected public name absent"
    assert continuation.startswith("--cursor v1."), "Missing continuation"
    assert _terminal(config, *continuation.split()) == ["ghillie"], "Wrong final page"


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
def test_bad_field(config: dict[str, str], flag: str, value: str, pointer: str) -> None:
    """Only allowlisted setting names may appear in error locations."""
    error = _command(config, "get", flag, value, expected=2)["error"]
    assert error["field"] == pointer, "Wrong profile field"
    assert error["received"] is None, "Reflected input"


@pytest.mark.parametrize(
    "args", [("update", "absent", "--cpu", "2"), ("delete", "absent")]
)
def test_absent_edit(
    config: dict[str, str], tmp_path: Path, args: tuple[str, ...]
) -> None:
    """Failed edits on a fresh host must leave no configuration directory."""
    error = _command(config, *args, expected=4)["error"]
    assert error["code"] == "PROFILE_MISSING", "Wrong missing target diagnostic"
    assert not list(tmp_path.iterdir()), "Absent edit created storage"


def _corrupt_inventory(config: dict[str, str], path: Path, marker: str) -> None:
    """Replace a real snapshot with a private canary."""
    _command(config, "create", "local")
    path.write_text(marker, encoding="utf-8")


def test_invalid_inventory(config: dict[str, str], tmp_path: Path) -> None:
    """Inspection refuses invalid storage without changing or disclosing it."""
    path = tmp_path / "khufu/profiles.json"
    original = secrets.token_hex(12)
    _corrupt_inventory(config, path, original)
    error = _machine(config, "agent-context", expected=6, canary=original)["error"]
    assert error["code"] == "CONTEXT_INVENTORY_UNAVAILABLE", "Wrong context diagnostic"
    assert path.read_text(encoding="utf-8") == original, "Inspection changed storage"


def test_existing_profile_reads_preserve_storage(
    config: dict[str, str], tmp_path: Path
) -> None:
    """Every read path keeps the same snapshot bytes, inode and write time."""
    _command(config, "create", "episodic", "--cpu", "2")
    path = tmp_path / "khufu/profiles.json"
    original = path.read_bytes()
    before = path.stat()
    for tokens, key, expected in (
        (("profile", "get", "episodic"), "profile", "episodic"),
        (("profile", "list"), "items", ["episodic"]),
        (("agent-context", "--limit", "200"), "profiles", ["episodic"]),
    ):
        result = _machine(config, *tokens)["result"]
        assert result[key] == expected, "Read did not see the saved name"
        after = path.stat()
        assert path.read_bytes() == original, "Read changed existing bytes"
        assert after.st_ino == before.st_ino, "Read replaced existing snapshot"
        assert after.st_mtime_ns == before.st_mtime_ns, "Read touched modification time"


def test_private_inventory_diagnostic(config: dict[str, str], tmp_path: Path) -> None:
    """Corrupt inventory never leaks the private classification or file data."""
    path = tmp_path / "khufu/profiles.json"
    marker = secrets.token_hex(16)
    _corrupt_inventory(config, path, marker)
    reporter = mock.Mock(side_effect=RuntimeError(marker))
    factory = mock.Mock(return_value="req_inventory")
    operation = Invocation(
        functools.partial(console.dispatch, env=config), factory, reporter
    )
    out, err = io.StringIO(), io.StringIO()
    assert invoke(["agent-context"], operation, stdout=out, stderr=err) == 6, (
        "Wrong inventory status"
    )
    reporter.assert_called_once_with(
        "PROFILE_UNSAFE", "agent-context", "storage", "req_inventory"
    )
    factory.assert_called_once_with()
    assert path.read_text(encoding="utf-8") == marker, "Corrupt snapshot changed"
    assert not out.getvalue(), "Inventory failure published a result"
    raw = err.getvalue()
    assert "req_inventory" not in raw, "Leaked request identifier"
    assert marker not in raw, "Leaked profile bytes"
    assert str(tmp_path) not in raw, "Leaked storage data"
    assert "PROFILE_UNSAFE" not in raw, "Leaked private classification"
    code = json.loads(raw)["error"]["code"]
    assert code == "CONTEXT_INVENTORY_UNAVAILABLE", "Inventory misclassified"
