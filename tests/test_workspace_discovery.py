"""Test the ordering of workspace validation and consumer access.

Exercise khufu.application.workspace with khufu.adapters.workspace.WorkspaceFile
and a trap that detects premature checkout access. Check sibling discovery,
ordering and containment against the consumer contracts on disk.
"""

import dataclasses as dc
import importlib.util
import secrets
import typing as typ
from pathlib import Path
from tempfile import TemporaryDirectory

import hypothesis
import pytest
from hypothesis import strategies as st
from pytest_bdd import given, scenario, then, when

from khufu.adapters.workspace import WorkspaceFile
from khufu.application.workspace import inspect_workspace
from khufu.domain.contract import Contract
from khufu.domain.workspace import (
    ApplicationMismatchError,
    MissingIdentityError,
    PinMismatchError,
    UnavailableWorkspaceError,
)
from khufu.schemas.contract_fields import ContractError
from khufu.schemas.envelope import encode
from khufu.schemas.workspace import WorkspaceError, decode
from tests.guide_examples import example
from tests.test_workspace import PIN, document

if typ.TYPE_CHECKING:
    from khufu.domain.workspace import Toolchain


def test_wrong_selection(tmp_path: Path) -> None:
    """A non-matching wheel must fail before looking for a missing checkout."""
    file = tmp_path / "khufu.workspace.toml"
    file.write_bytes(document())
    with pytest.raises(PinMismatchError) as caught:
        inspect_workspace(WorkspaceFile(file), dc.replace(PIN, wheel_sha256="c" * 64))
    assert caught.value.field == "wheel_sha256", "Wrong pin refusal"


class Trap:
    """Fail at the earliest checkout access, before metadata can be read."""

    def __init__(self, data: bytes) -> None:
        """Hold an independently supplied document."""
        self.read_count = 0
        self.data = data
        self.opened: list[str] = []

    def read(self) -> bytes:
        """Supply workspace input.

        Returns
        -------
        bytes
            The test document.
        """
        self.read_count += 1
        return self.data

    def checkout(self, path: str) -> typ.Never:
        """Record all attempts to open a consumer.

        Raises
        ------
        AssertionError
            On every attempted checkout.
        """
        self.opened.append(path)
        msg = "Consumer access"
        raise AssertionError(msg)


@hypothesis.given(
    st.sampled_from(("version", "wheel_sha256", "release_lock_sha256")),
    st.integers(1, 999),
)
def test_one_field_changes(field: str, number: int) -> None:
    """No different selected version or digest can reach an application."""
    source = Trap(document())
    replacement = f"1.0.0rc{number}" if field == "version" else f"{number:064x}"
    selected = dc.replace(PIN, **{field: replacement})
    with pytest.raises(PinMismatchError) as caught:
        inspect_workspace(source, selected)
    assert caught.value.field == field, "Wrong mismatch field"
    assert not source.opened, "Consumer metadata read before pin validation"


def test_reachable_trap() -> None:
    """A matching pin actually reaches the first checkout."""
    source = Trap(document())
    with pytest.raises(AssertionError, match="Consumer access"):
        inspect_workspace(source, PIN)
    assert source.read_count == 1, "Expected a single workspace read"
    assert source.opened == ["../episodic"], "Wrong consumer path"


@pytest.mark.parametrize(
    ("data", "selected", "error"),
    [
        (document(), None, MissingIdentityError),
        (document().replace(b"0.1.0", b"*"), PIN, WorkspaceError),
        (document().replace(b"khufu-cli", b"khufu"), PIN, WorkspaceError),
    ],
)
def test_bad_identity(
    data: bytes, selected: Toolchain | None, error: type[ValueError]
) -> None:
    """Missing and malformed pins are refused before consumer metadata access."""
    source = Trap(data)
    with pytest.raises(error):
        inspect_workspace(source, selected)
    assert not source.opened, "Checkout reached"


def test_unavailable_mapping(monkeypatch: pytest.MonkeyPatch) -> None:
    """An inaccessible checkout exposes only its validated application ID."""
    source = Trap(document())

    def unavailable(path: str) -> typ.Never:
        """Simulate a port refusing to open a mapped checkout.

        Raises
        ------
        OSError
            Always.
        """
        raise OSError(path)

    monkeypatch.setattr(source, "checkout", unavailable)
    with pytest.raises(UnavailableWorkspaceError) as caught:
        inspect_workspace(source, PIN)
    assert caught.value.application == "episodic", "Wrong unavailable mapping"
    assert "../episodic" not in str(caught.value), "Checkout path exposed"


def _prepare(root: Path, name: str) -> None:
    """Install consumer-specific files without importing consumer modules."""
    base = root / name
    chart = base / "charts" / name
    chart.mkdir(parents=True)
    (base / "Dockerfile").touch()
    fixture = Path(__file__).parent / "fixtures/contracts" / f"{name}.toml"
    (base / ".khufu.toml").write_bytes(fixture.read_bytes())
    overlay = (
        chart / "values.local.yaml"
        if name == "episodic"
        else base / "tests/helm/fixtures/values_local.yaml"
    )
    overlay.parent.mkdir(parents=True, exist_ok=True)
    overlay.touch()


def test_absolute_and_mismatch(tmp_path: Path) -> None:
    """An absolute selection must still match its declared identifier."""
    _prepare(tmp_path, "episodic")
    file = tmp_path / "khufu.workspace.toml"
    file.write_bytes(document(mappings=f'other = "{tmp_path}/episodic"'))
    with pytest.raises(ApplicationMismatchError) as caught:
        inspect_workspace(WorkspaceFile(file), PIN)
    assert caught.value.application == "other", "Wrong mapping"


def test_missing_workspace(tmp_path: Path) -> None:
    """An unreadable local workspace cannot trigger automatic selection."""
    with pytest.raises(UnavailableWorkspaceError) as caught:
        inspect_workspace(WorkspaceFile(tmp_path), PIN)
    assert caught.value.application is None, "Missing workspace ignored"


def test_missing_checkout(tmp_path: Path) -> None:
    """A missing consumer after pin verification remains a contract failure."""
    file = tmp_path / "khufu.workspace.toml"
    file.write_bytes(document(mappings='demo = "missing"'))
    with pytest.raises(ContractError) as caught:
        inspect_workspace(WorkspaceFile(file), PIN)
    assert caught.value.failure.code == "INVALID_CONTRACT", "Wrong discovery layer"


@scenario("features/workspace.feature", "Inspect two selected siblings")
def test_siblings() -> None:
    """Workspace discovery remains anchored to the workspace directory."""


@scenario(
    "features/workspace.feature", "A workspace cannot relax an application boundary"
)
def test_boundary() -> None:
    """Allow siblings only at the workspace mapping boundary."""


@given(
    "a workspace naming sibling applications in reverse order",
    target_fixture="workspace",
)
def siblings(tmp_path: Path) -> WorkspaceFile:
    """Set up distinct consumers alongside a workspace.

    Returns
    -------
    WorkspaceFile
        An explicit selection of both applications.
    """
    for name in ("episodic", "ghillie"):
        _prepare(tmp_path, name)
    file = tmp_path / "estate/khufu.workspace.toml"
    file.parent.mkdir()
    file.write_text(example("workspace-v1", "toml"), encoding="utf-8")
    return WorkspaceFile(file)


@when("it is inspected from an unrelated directory", target_fixture="observations")
def inspect_siblings(
    workspace: WorkspaceFile, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> tuple[Contract, ...]:
    """Exercise the actual service after changing directories.

    Returns
    -------
    tuple[Contract,...]
        Discovered consumer descriptions.
    """
    other = tmp_path / "foreign"
    other.mkdir()
    monkeypatch.chdir(other)
    return inspect_workspace(workspace, PIN)


@then("each application's own chart binding survives in identifier order")
def check_observations(observations: tuple[Contract, ...]) -> None:
    """Require unique consumer properties rather than mere success."""
    first, second = observations
    assert isinstance(first, Contract), "Wrong result"
    assert first.application == "episodic", "Wrong mapping order"
    assert second.application == "ghillie", "Missing Ghillie"
    bindings = tuple(item.chart.bindings.application_secret for item in observations)
    expected = ("existingSecretName", "secrets.existingSecretName")
    assert bindings == expected, "Consumer-specific binding paths changed"


@given("one chart overlay points outside its checkout")
def external_overlay(tmp_path: Path) -> None:
    """Link one real chart input to the neighbouring application."""
    overlay = tmp_path / "episodic/charts/episodic/values.local.yaml"
    overlay.unlink()
    overlay.symlink_to(tmp_path / "ghillie/tests/helm/fixtures/values_local.yaml")


@when("the workspace is inspected with the exact toolchain", target_fixture="issue")
def inspect_boundary(workspace: WorkspaceFile) -> ContractError:
    """Capture a contained-path refusal.

    Returns
    -------
    ContractError
        Consumer discovery problem.
    """
    with pytest.raises(ContractError) as caught:
        inspect_workspace(workspace, PIN)
    return caught.value


@then("the escaping application overlay is refused")
def check_refusal(issue: ContractError) -> None:
    """Preserve the underlying consumer field."""
    expected = ("INVALID_CONTRACT", "/chart/values/0")
    assert (issue.failure.code, issue.failure.field) == expected, "Wrong overlay"


def test_workspace_example() -> None:
    """The documented illustrative workspace must parse with both consumer IDs."""
    source = example("workspace-v1", "toml")
    parsed = decode(source.encode())
    expected = (("episodic", "../episodic"), ("ghillie", "../ghillie"))
    assert parsed.applications == expected, "Example mappings changed"
    assert parsed.toolchain == PIN, "Example identity changed"


def test_relative_anchor(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Changing cwd cannot redirect a previously selected relative workspace."""
    original = tmp_path / "original"
    decoy = tmp_path / "decoy"
    for parent in (original, decoy):
        (parent / "estate").mkdir(parents=True)
        (parent / "demo").mkdir()
        (parent / "demo/.khufu.toml").write_text(parent.name, encoding="utf-8")
    monkeypatch.chdir(original)
    workspace = WorkspaceFile(Path("estate/khufu.workspace.toml"))
    monkeypatch.chdir(decoy)
    source = workspace.checkout("../demo")
    assert source.read() == b"original", "Later working directory redirected checkout"


def test_unknown_consumer_key(tmp_path: Path) -> None:
    """Forward the safe consumer diagnostic across the workspace boundary."""
    _prepare(tmp_path, "episodic")
    file = tmp_path / "khufu.workspace.toml"
    file.write_bytes(document(mappings='episodic = "episodic"'))
    contract = tmp_path / "episodic/.khufu.toml"
    key = "probe" + secrets.token_hex(18)
    contract.write_bytes(f'{key} = "value"\n'.encode() + contract.read_bytes())
    with pytest.raises(ContractError) as caught:
        inspect_workspace(WorkspaceFile(file), PIN)
    failure = caught.value.failure
    wire = encode(failure, command="app get", request_id="probe")
    if key in wire or key in repr(failure):
        pytest.fail("Unsafe consumer key diagnostic")
    assert failure.field is not None, "Missing root pointer"
    assert not failure.field, "Expected the root of the consumer document"
    assert "schema_version" in failure.allowed, "Missing consumer alternatives"


@hypothesis.given(
    st.dictionaries(
        st.from_regex(r"[a-z0-9][a-z0-9_-]*", fullmatch=True),
        st.text(alphabet="ab01_-", min_size=1, max_size=12),
        min_size=1,
        max_size=5,
    )
)
def test_mapping_order(names: dict[str, str]) -> None:
    """Check sorted IDs and their individual paths through discovery on disk."""
    with TemporaryDirectory() as folder:
        root = Path(folder)
        mappings = {}
        for index, name in enumerate(sorted(names, reverse=True)):
            directory = f"{index}-{names[name]}"
            _prepare(root / directory, "episodic")
            mappings[name] = f"{directory}/episodic"
            file = root / mappings[name] / ".khufu.toml"
            text = file.read_text(encoding="utf-8")
            file.write_text(
                text.replace('application = "episodic"', f'application = "{name}"'),
                encoding="utf-8",
            )
        data = document(
            mappings="\n".join(f'{key} = "{value}"' for key, value in mappings.items())
        )
        assert decode(data).applications == tuple(sorted(mappings.items())), (
            "Mapping drift"
        )
        path = root / "khufu.workspace.toml"
        path.write_bytes(data)
        contracts = inspect_workspace(WorkspaceFile(path), PIN)
        assert [item.application for item in contracts] == sorted(names), (
            "Discovery order changed"
        )


def test_published_reader(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The guide reads both siblings and rejects a different selected wheel."""
    siblings(tmp_path)
    script = tmp_path / "reader.py"
    script.write_text(example("workspace-reader", "python"), encoding="utf-8")
    monkeypatch.chdir(tmp_path)
    spec = importlib.util.spec_from_file_location("workspace_reader", script)
    assert spec is not None, "Missing published reader specification"
    assert spec.loader is not None, "Missing published reader loader"
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    reader = module.read_estate
    contracts = reader(**dc.asdict(PIN))
    check_observations(contracts)
    with pytest.raises(PinMismatchError) as caught:
        reader(**dc.asdict(dc.replace(PIN, wheel_sha256="c" * 64)))
    assert caught.value.field == "wheel_sha256", "Wrong example refusal"
