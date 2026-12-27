"""Exercise the discovery console with the shared generated command registry.

The scenario in tests/features/app_discovery.feature covers read-only inventory
and paging. Additional checks exercise pin refusal before access, selected
checkout isolation and the public contract shared with agent context.
"""

import json
import socket
import typing as typ
from pathlib import Path

import hypothesis
import pytest
from pytest_bdd import given, scenario, then, when

from khufu import console
from khufu.adapters.workspace import WorkspaceFile
from khufu.cli.descriptors import COMMANDS
from khufu.domain.workspace import Toolchain
from khufu.schemas.bounds import Page, select_page
from khufu.schemas.envelope import Success
from khufu.schemas.workspace import decode
from tests.discovery_state import checkout_state, expected_contract, use_local_workspace
from tests.test_console_context import _invoke
from tests.test_contract_discovery import _checkout

if typ.TYPE_CHECKING:
    from syrupy.assertion import SnapshotAssertion

PIN = Toolchain("khufu-cli", "0.1.0", "a" * 64, "b" * 64)


def test_absent(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Only absence implies an empty inventory."""
    local = use_local_workspace(monkeypatch, tmp_path)
    assert json.loads(_invoke(capsys, 0, "app", "list"))["result"]["items"] == [], (
        "Unexpected applications"
    )
    local.write_bytes(b"")
    _invoke(capsys, 2, "app", "list")


@pytest.fixture
def workspace(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Bind the workspace independently of the caller directory.

    Returns
    -------
    Path
        Root containing the two consumer fixtures.
    """
    for app in ("episodic", "ghillie"):
        _checkout(tmp_path / app, app)
    target = tmp_path / "workspace" / "khufu.workspace.toml"
    target.parent.mkdir()
    target.write_text(
        f"""schema_version = 1
[applications]
ghillie = "{tmp_path}/ghillie"
episodic = "../episodic"
[toolchain]
distribution = "khufu-cli"
version = "0.1.0"
wheel_sha256 = "{PIN.wheel_sha256}"
release_lock_sha256 = "{PIN.release_lock_sha256}"
""",
        encoding="utf-8",
    )
    monkeypatch.setenv("KHUFU_WORKSPACE", str(target))
    monkeypatch.setattr(console, "selection", lambda _: PIN)
    return tmp_path


@scenario("features/app_discovery.feature", "Inspect two mapped checkouts")
def test_discovery() -> None:
    """Test read-only pagination."""


@given("two inert checkouts with trapped imports and hooks", target_fixture="before")
def trapped_apps(
    workspace: Path, monkeypatch: pytest.MonkeyPatch
) -> dict[Path, bytes | None]:
    """Install reachable traps for each forbidden effect.

    Returns
    -------
    dict[Path,bytes|None]
        The initial files.
    """
    for app in ("episodic", "ghillie"):
        root = workspace / app
        (root / f"{app}.py").write_text("raise RuntimeError('trap')", encoding="utf-8")
        hook = Path(root, "hook")
        hook.write_text("#!/bin/sh\ntouch executed\n", encoding="utf-8")
        hook.chmod(0o700)
        monkeypatch.syspath_prepend(str(root))
    for module, attribute in [
        (socket, "getaddrinfo"),
        (socket.socket, "connect"),
    ]:
        monkeypatch.setattr(module, attribute, pytest.fail)
    monkeypatch.setattr("subprocess.Popen", pytest.fail)
    return checkout_state(workspace)


@when("I page through the installed command surface", target_fixture="ids")
def page_apps(capsys: pytest.CaptureFixture[str]) -> list[str]:
    """Use a cursor emitted by the shared writer.

    Returns
    -------
    list[str]
        Ordered IDs from both pages.
    """
    first = json.loads(_invoke(capsys, 0, "app", "list", "--limit", "1"))
    second = json.loads(
        _invoke(
            capsys, 0, "app", "list", "--limit", "1", "--cursor", first["next_cursor"]
        )
    )
    assert not second["truncated"], "Unexpected continuation"
    return [
        r["application"] for page in [first, second] for r in page["result"]["items"]
    ]


@then("each public application appears once without executing consumer code")
def check_apps(
    ids: list[str],
    workspace: Path,
    before: dict[Path, bytes | None],
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Confirm inventory sharing and inert checkout contents."""
    assert ids == ["episodic", "ghillie"], "Incorrect inventory"
    context = json.loads(_invoke(capsys, 0, "agent-context"))
    applications = context["result"]["applications"]
    for _ in range(len(COMMANDS) + len(ids)):
        if not context["truncated"]:
            break
        assert context["next_cursor"], "Missing continuation"
        context = json.loads(
            _invoke(capsys, 0, "agent-context", "--cursor", context["next_cursor"])
        )
        applications.extend(context["result"]["applications"])
    assert not context["truncated"], "Unterminated inventory"
    assert applications == ids, "Inconsistent discovery"
    assert checkout_state(workspace) == before, "Checkout changed"


def test_invalid_sibling(
    workspace: Path, capsys: pytest.CaptureFixture[str], snapshot: SnapshotAssertion
) -> None:
    """An invalid sibling only prevents aggregate discovery."""
    entries = json.loads(_invoke(capsys, 0, "app", "list"))["result"]
    assert entries == snapshot, "Public inventory changed"
    path = workspace / "ghillie" / "Dockerfile"
    path.unlink()
    path.symlink_to(workspace / "episodic" / "Dockerfile")
    err = json.loads(_invoke(capsys, 2, "app", "list"))["error"]
    assert err["field"] == "/image/dockerfile", "Wrong containment refusal"
    assert err == snapshot, "Diagnostic changed"
    result = json.loads(_invoke(capsys, 0, "app", "get", "episodic"))["result"]
    assert result["functional"] == ["series-profile-create-read"], "Wrong operation"
    missing = json.loads(_invoke(capsys, 4, "app", "get", "missing"))["error"]
    assert missing["code"] == "APPLICATION_NOT_FOUND", "Wrong missing app"


def _alter_workspace(root: Path, before: bytes, after: bytes) -> None:
    """Change one declaration and require the negative control to take effect."""
    path = root / "workspace" / "khufu.workspace.toml"
    original = path.read_bytes()
    assert original.count(before) == 1, "Ambiguous workspace mutation"
    path.write_bytes(original.replace(before, after))


def test_pin_first(
    workspace: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Mismatch must precede even a single checkout access."""
    monkeypatch.setattr(WorkspaceFile, "checkout", pytest.fail)
    _alter_workspace(workspace, b"0.1.0", b"0.1.1")
    err = json.loads(_invoke(capsys, 5, "app", "get", "episodic"))["error"]
    assert err["code"] == "TOOLCHAIN_PIN_MISMATCH", "Wrong classification"
    assert err["field"] == "/toolchain/version", "Lost mismatched field"
    monkeypatch.setattr(console, "selection", lambda _: None)
    missing = json.loads(_invoke(capsys, 2, "agent-context"))["error"]
    assert missing["code"] == "MISSING_TOOLCHAIN_IDENTITY", "Wrong selection error"


def test_wrong_application(workspace: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """A valid checkout under the wrong mapping must produce a safe conflict."""
    _alter_workspace(workspace, b"episodic =", b"other =")
    issue = json.loads(_invoke(capsys, 5, "app", "get", "other"))["error"]
    assert issue["code"] == "APPLICATION_ID_MISMATCH", "Wrong conflict"
    assert issue["field"] == "/applications/other", "Wrong mapping"


@hypothesis.given(
    names=hypothesis.strategies.lists(
        hypothesis.strategies.from_regex(r"[a-z]{2,9}", fullmatch=True),
        unique=True,
        min_size=1,
        max_size=10,
    ),
    limit=hypothesis.strategies.integers(1, 9),
)
def test_public_pages(names: list[str], limit: int) -> None:
    """Workspace order, checkout paths and page boundaries preserve each ID."""
    entries = "".join(f'{name} = "../{name}"\n' for name in names)
    data = f"""schema_version = 1
[toolchain]
distribution = "khufu-cli"
version = "0.1.0"
wheel_sha256 = "{PIN.wheel_sha256}"
release_lock_sha256 = "{PIN.release_lock_sha256}"
[applications]
{entries}"""
    mappings = decode(data.encode()).applications
    assert mappings == tuple((name, f"../{name}") for name in sorted(names)), (
        "Application set changed"
    )
    page = Page(tuple(name for name, _ in mappings), "fixture")
    values: dict[str, object] = {"limit": limit}
    recovered = []
    for _ in names:
        result = select_page(page, "app.list", values, "req_" + "0" * 16)
        assert isinstance(result, Success), "Rejected valid page"
        rows = result.result["items"]
        assert isinstance(rows, list), "Missing page"
        recovered.extend(rows)
        if not result.truncated:
            break
        values["cursor"] = result.next_cursor
    assert recovered == sorted(names), "List order changed"


def test_unselected(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A missing selection cannot attest its own workspace pin."""
    monkeypatch.setenv("KHUFU_CANDIDATE_WHEEL", str(tmp_path))
    assert console.selection({}) is None, "Read an ambient candidate"
    with pytest.raises(console.WorkspaceError):
        console.selection({"KHUFU_CANDIDATE_WHEEL": str(tmp_path)})


def test_sibling_mapping(workspace: Path) -> None:
    """The relative sibling mapping and its absolute equivalent agree."""
    source = WorkspaceFile(workspace / "workspace" / "khufu.workspace.toml")
    relative = source.checkout("../episodic")
    absolute = source.checkout(str(workspace / "episodic"))
    expected = (workspace / "episodic" / ".khufu.toml").read_bytes()
    assert relative.read() == absolute.read() == expected, "Wrong mapped checkout"


@pytest.mark.parametrize("name", ["episodic", "ghillie"])
def test_public_contract(
    workspace: Path, capsys: pytest.CaptureFixture[str], name: str
) -> None:
    """Expose the same selected public facts, excluding paths and Secret sources."""
    expected = expected_contract(name)
    result = json.loads(_invoke(capsys, 0, "app", "get", name))["result"]
    assert result == expected, "Unexpected public contract"
    selected = _invoke(
        capsys, 0, "agent-context", "--application", name, "--limit", "60"
    )
    assert json.loads(selected)["result"]["application_contracts"] == [expected], (
        "Application selection leaked another contract"
    )


def test_detailed_inventory(
    workspace: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Follow continuations and prove metadata changes invalidate cursors."""
    path = workspace / "ghillie" / ".khufu.toml"
    extra = (
        b'fixtures=["seed-reports"]\n[services.cache]\n'
        b'client_protocol="redis"\ntopology="single-primary"\n'
        b"[storage]\npersistence_required=true\n"
    )
    path.write_bytes(path.read_bytes() + extra)
    items = json.loads(_invoke(capsys, 0, "app", "list"))["result"]["items"]
    expected = [
        json.loads(_invoke(capsys, 0, "app", "get", row["application"]))["result"]
        for row in items
    ]
    assert expected[1]["cache_requirements"] == {
        "client_protocol": "redis",
        "topology": "single-primary",
    }, "Lost cache requirements"
    assert expected[1]["fixtures"] == ["seed-reports"], "Lost fixtures"
    assert expected[1]["persistence_required"] is True, "Lost persistence"
    args = ("agent-context", "--detail", "--limit", "7")
    cursor = []
    actual = []
    for _ in range(len(COMMANDS)):
        text = _invoke(capsys, 0, *args, *cursor)
        assert len(text.encode()) <= 65536, "Oversized application page"
        page = json.loads(text)
        assert page["result"]["profiles"] == [], (
            "Expanded contracts leaked into profiles"
        )
        actual.extend(page["result"]["application_contracts"])
        if not page["truncated"]:
            break
        cursor = ["--cursor", page["next_cursor"]]
    else:
        pytest.fail("No final page")
    assert actual == expected, "Detail pages disagree with app get"
    path.write_bytes(path.read_bytes().replace(b"=true", b"=false"))
    issue = json.loads(_invoke(capsys, 5, *args, *cursor))["error"]
    assert issue["code"] == "STALE_PAGE", "Stale application metadata"


def test_binding_changes(workspace: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """Preserve distinct configured chart paths and database identities."""
    path = workspace / "ghillie/.khufu.toml"
    declaration = path.read_text(encoding="utf-8")
    fields = {
        "image.repository": "container.source",
        "image.tag": "container.version",
        "image.pullPolicy": "container.policy",
        'database = "ghillie"': 'database = "reports"',
        'owner = "ghillie"': 'owner = "writer"',
        "[chart.bindings]": (
            '[chart.bindings]\ningress_enabled="net.on"\ningress_host="net.name"'
        ),
    }
    for old, new in fields.items():
        assert old in declaration, "Fixture changed"
        declaration = declaration.replace(old, new)
    path.write_text(declaration, encoding="utf-8")
    result = json.loads(_invoke(capsys, 0, "app", "get", "ghillie"))["result"]
    assert result["image_bindings"] == {
        "repository": "container.source",
        "tag": "container.version",
        "pull_policy": "container.policy",
    }, "Lost overridden image bindings"
    assert result["ingress_bindings"] == {"enabled": "net.on", "host": "net.name"}, (
        "Lost ingress"
    )
    postgres = result["postgres_requirements"]
    assert postgres["database"] == "reports", "Lost database ID"
    assert postgres["owner"] == "writer", "Lost database owner"


def test_unreadable_workspace(
    workspace: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Keep operating system errors distinct from absent workspaces."""
    blocked = workspace / "episodic/Dockerfile/khufu.workspace.toml"
    monkeypatch.setenv("KHUFU_WORKSPACE", str(blocked))
    text = _invoke(capsys, 2, "app", "list")
    assert json.loads(text)["error"]["code"] == "INVALID_WORKSPACE", (
        "Wrong lookup failure"
    )
    assert str(workspace) not in text, "Private workspace path disclosed"


def test_mount_change(workspace: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """A changed mount with the same count invalidates the expanded cursor."""
    args = ("agent-context", "--detail", "--limit", "1")
    cursor = json.loads(_invoke(capsys, 0, *args))["next_cursor"]
    assert cursor, "No continuation"
    get = ("app", "get", "episodic")
    before = json.loads(_invoke(capsys, 0, *get))["result"]
    (mount,) = before["writable_paths"]
    path = workspace / "episodic/.khufu.toml"
    path.write_bytes(path.read_bytes().replace(mount.encode(), b"/var/cache"))
    after = json.loads(_invoke(capsys, 0, *get))["result"]
    assert after == {**before, "writable_paths": ["/var/cache"]}, "Lost mount change"
    _assert_stale(capsys, args, cursor)


def test_listing_revision(workspace: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """Changing cache requirements invalidates an outstanding summary cursor."""
    args = ("app", "list", "--limit", "1")
    before = json.loads(_invoke(capsys, 0, *args))
    cursor = before["next_cursor"]
    assert cursor, "Missing continuation"
    path = workspace / "ghillie/.khufu.toml"
    extra = b'[services.cache]\nclient_protocol="redis"\ntopology="single-primary"\n'
    path.write_bytes(path.read_bytes() + extra)
    after = json.loads(_invoke(capsys, 0, *args))
    assert after["result"] == before["result"], "Changed unrelated first row"
    assert after["next_cursor"] != cursor, "Unchanged revision"
    _assert_stale(capsys, args, cursor)


def _assert_stale(
    capsys: pytest.CaptureFixture[str], args: tuple[str, ...], cursor: str
) -> None:
    """Reject continuations after changing the projected workspace."""
    issue = _invoke(capsys, 5, *args, "--cursor", cursor)
    assert json.loads(issue)["error"]["code"] == "STALE_PAGE", "Stale page accepted"
