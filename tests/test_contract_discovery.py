"""Validate application discovery on disk without importing consumer code."""

import importlib
import sys
import typing as typ
from importlib import machinery
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest
from hypothesis import given as generate
from hypothesis import strategies as st

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    import types
from pytest_bdd import given, scenario, then, when

from khufu.adapters.contract import Checkout
from khufu.application.contract import discover
from khufu.domain.contract import Contract
from khufu.schemas.contract import ContractError
from khufu.schemas.envelope import encode


def test_absent(tmp_path: Path) -> None:
    """An empty root is not an implicit application."""
    empty = Checkout(tmp_path)
    with pytest.raises(ContractError) as caught:
        discover(empty)
    assert caught.value.failure.field is not None, "Missing document pointer"
    assert not caught.value.failure.field, "Wrong document location"


def _checkout(root: Path, name: str = "episodic") -> Path:
    """Materialize the pinned witness's local path requirements.

    Returns
    -------
    Path
        The consumer checkout root.
    """
    fixture = Path(__file__).parent / "fixtures/contracts" / f"{name}.toml"
    root.mkdir()
    (root / ".khufu.toml").write_bytes(fixture.read_bytes())
    (root / "Dockerfile").touch()
    (root / "charts" / name).mkdir(parents=True)
    values = (
        "tests/helm/fixtures/values_local.yaml"
        if name == "ghillie"
        else f"charts/{name}/values.local.yaml"
    )
    (root / values).parent.mkdir(exist_ok=True, parents=True)
    (root / values).touch()
    return root


@pytest.mark.parametrize(
    ("name", "binding", "variable"),
    [
        ("ghillie", "secrets.existingSecretName", "GHILLIE_DATABASE_URL"),
        ("episodic", "existingSecretName", "DATABASE_URL"),
    ],
)
def test_consumer_inputs(
    tmp_path: Path, name: str, binding: str, variable: str
) -> None:
    """Each consumer keeps its own chart path and runtime key."""
    result = discover(Checkout(_checkout(tmp_path / name, name)))
    assert result.chart.bindings.application_secret == binding, "Wrong chart path"
    assert result.environment[0].name == variable, "Wrong runtime key"
    assert result.environment[0].codec == "postgresql-asyncpg-uri", "Wrong protocol"


@pytest.mark.parametrize(
    ("relative", "pointer"),
    [
        (".khufu.toml", ""),
        ("Dockerfile", "/image/dockerfile"),
        ("charts/episodic/values.local.yaml", "/chart/values/0"),
    ],
)
@pytest.mark.parametrize("target", ["sibling", "loop", "missing", "directory"])
def test_refuse_external_files(
    tmp_path: Path, relative: str, pointer: str, target: str
) -> None:
    """Even a shared path prefix cannot grant access to a sibling."""
    root = _checkout(tmp_path / "app")
    path = root / relative
    sibling = tmp_path / "app-other"
    path.rename(sibling)
    destination = {
        "sibling": sibling,
        "loop": path,
        "missing": root / "missing",
        "directory": root,
    }
    path.symlink_to(destination[target])
    with pytest.raises(ContractError) as caught:
        discover(Checkout(root))
    assert caught.value.failure.field == pointer, "Wrong checkout failure"


@pytest.mark.parametrize(
    ("relative", "pointer"),
    [("app", "/image/context"), ("charts/episodic", "/chart/path")],
)
@pytest.mark.parametrize("target", ["sibling", "missing", "file"])
def test_required_directory(
    tmp_path: Path, relative: str, pointer: str, target: str
) -> None:
    """Check each directory independently, even when values live under it."""
    root = _checkout(tmp_path / "consumer")
    document = root / ".khufu.toml"
    document.write_bytes(
        document.read_bytes().replace(b'context = "."', b'context = "app"')
    )
    (root / "app").mkdir()
    assert discover(Checkout(root)).image.context == "app", "Invalid baseline"
    path = root / relative
    sibling = path.rename(tmp_path / "consumer-other")
    match target:
        case "sibling":
            path.symlink_to(sibling)
        case "file":
            path.touch()
        case "missing":
            assert not path.exists(), "Directory still present"
    with pytest.raises(ContractError) as caught:
        discover(Checkout(root))
    assert caught.value.failure.field == pointer, "Wrong directory location"


@generate(
    st.integers(min_value=1, max_value=8),
    st.sampled_from(["internal", "external"]),
    st.lists(st.sampled_from([".", "..", ""]), max_size=6),
)
def test_link_chain(depth: int, destination: str, parts: list[str]) -> None:
    """Require public checkout validation to agree with the canonical target."""
    with TemporaryDirectory() as folder:
        root = Path(folder) / "app"
        root.mkdir()
        target = (root.parent if destination == "external" else root) / "values"
        target.touch()
        for index in range(depth):
            link = root / f"link{index}"
            link.symlink_to(target)
            target = link
        path = "/".join([".", *parts, target.name])
        checkout = Checkout(root)
        resolved = (root / path).resolve()
        valid = resolved.is_relative_to(root.resolve()) and resolved.is_file()
        if ".." in parts or not valid:
            with pytest.raises(OSError, match="checkout"):
                checkout.require(path, directory=False)
        else:
            checkout.require(path, directory=False)


def test_contained_symlink(tmp_path: Path) -> None:
    """Allow a linked contract inside the same canonical checkout."""
    root = _checkout(tmp_path / "app")
    path = root / ".khufu.toml"
    path.rename(root / "local.toml")
    path.symlink_to("local.toml")
    assert discover(Checkout(root)).application == "episodic", "Internal link rejected"


def _denied() -> bytes:
    """Simulate a permission refusal.

    Raises
    ------
    PermissionError
        On every attempted read.
    """
    raise PermissionError


def test_unreadable(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """An OS read refusal produces a safe document error even under root."""
    checkout = Checkout(tmp_path)
    monkeypatch.setattr(checkout, "read", _denied)
    with pytest.raises(ContractError) as caught:
        discover(checkout)
    assert caught.value.failure.field is not None, "Missing document pointer"
    assert not caught.value.failure.field, "Wrong read error"


@scenario("features/contract_discovery.feature", "Inspect a trapped checkout")
def test_trap() -> None:
    """Inspecting an application must never import it."""


@scenario("features/contract_discovery.feature", "Reject an escaping chart value")
def test_escape() -> None:
    """An external symlink must be refused without reading its contents."""


@given("a valid application with a trapped import", target_fixture="root")
def trapped(tmp_path: Path) -> Path:
    """Install a consumer import trap.

    Returns
    -------
    Path
        The prepared checkout root.
    """
    root = _checkout(tmp_path / "app")
    trap = "from pathlib import Path\nPath(__file__).with_suffix('.ran').touch()\n"
    (root / "episodic.py").write_text(trap, encoding="utf-8")
    return root


def _monitor_checkout(root: Path, monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Record imports by origin, including modules removed before discovery returns.

    Returns
    -------
    list[str]
        Names resolved from the checkout by the standard path finder.
    """
    observed: list[str] = []
    find = machinery.PathFinder.find_spec

    def watch(
        fullname: str,
        path: cabc.Sequence[str] | None = None,
        target: types.ModuleType | None = None,
    ) -> machinery.ModuleSpec | None:
        """Observe the real lookup without changing its resolution.

        Returns
        -------
        machinery.ModuleSpec | None
            The original module specification.
        """
        spec = find(fullname, path, target)
        if spec is not None:
            locations = list(spec.submodule_search_locations or ())
            if spec.origin:
                locations.append(spec.origin)
            if any(Path(item).resolve().is_relative_to(root) for item in locations):
                observed.append(fullname)
        return spec

    monkeypatch.setattr(machinery.PathFinder, "find_spec", staticmethod(watch))
    return observed


def _prove_monitor(root: Path, observed: list[str]) -> None:
    """Require the monitor and sentinel to detect an actual consumer import."""
    try:
        importlib.import_module("episodic")
        assert "episodic" in observed, "Monitor missed a checkout import"
        assert (root / "episodic.ran").is_file(), "Sentinel did not run"
    finally:
        sys.modules.pop("episodic", None)


@when("the consumer is discovered twice", target_fixture="results")
def inspect_twice(
    root: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> tuple[Contract, Contract]:
    """Change caller directories between two reads of the same root.

    Returns
    -------
    tuple[Contract, Contract]
        Both independent observations.
    """
    monkeypatch.syspath_prepend(str(root))
    assert "episodic" not in sys.modules, "Consumer already imported"
    observed = _monitor_checkout(root.resolve(), monkeypatch)
    other = tmp_path / "other"
    other.mkdir()
    observations = []
    snapshots = []
    for caller in (tmp_path, other, None):
        before = {
            path: path.read_bytes() if path.is_file() else None
            for path in root.rglob("*")
        }
        snapshots.append(before)
        if caller is not None:
            monkeypatch.chdir(caller)
            observations.append(discover(Checkout(root)))
    assert snapshots[0] == snapshots[1] == snapshots[2], (
        "Discovery changed the checkout"
    )
    assert not (root / "episodic.ran").exists(), "Imported the application"
    assert not observed, "Discovery imported code from the checkout"
    _prove_monitor(root, observed)
    return observations[0], observations[1]


@then("the same application is returned without touching the checkout")
def check_same(results: tuple[Contract, Contract]) -> None:
    """Require actual discovery alongside the absence of side effects."""
    first, second = results
    assert isinstance(first, Contract), "Expected an immutable application contract"
    assert first.application == "episodic", "Wrong application"
    assert first == second, "Discovery depends on caller directory"


@given(
    "an application referencing a sibling checkout through a symlink",
    target_fixture="root",
)
def escaping(tmp_path: Path) -> Path:
    """Link the values file outside the repository.

    Returns
    -------
    Path
        The checkout root.
    """
    root = _checkout(tmp_path / "app")
    path = root / "charts/episodic/values.local.yaml"
    path.unlink()
    sibling = tmp_path / "values.yaml"
    sibling.touch()
    path.symlink_to(sibling)
    return root


@when("the invalid checkout is inspected", target_fixture="problem")
def inspect_invalid(root: Path) -> ContractError:
    """Capture the structured checkout failure.

    Returns
    -------
    ContractError
        The observed validation problem.
    """
    with pytest.raises(ContractError) as caught:
        discover(Checkout(root))
    return caught.value


@then("discovery reports the precise chart value")
def check_problem(problem: ContractError) -> None:
    """Include the array element in the JSON Pointer."""
    assert problem.failure.field == "/chart/values/0", "Wrong chart value location"


def test_foreign_failure(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A missing file reports the same error from either working directory."""
    root = _checkout(tmp_path / "consumer")
    (root / "Dockerfile").unlink()
    errors = []
    documents = []
    for name in ("left", "right"):
        folder = tmp_path / name
        folder.mkdir()
        (folder / "Dockerfile").touch()
        monkeypatch.chdir(folder)
        with pytest.raises(ContractError) as caught:
            discover(Checkout(root))
        errors.append(caught.value.failure)
        documents.append(
            encode(caught.value.failure, command="app get", request_id="probe")
        )
    assert documents[0] == documents[1], "Different serialized responses"
    assert errors[0] == errors[1], "Different diagnostics"
    assert errors[0].field == "/image/dockerfile", "Wrong failure"


def test_distinct_bindings(tmp_path: Path) -> None:
    """Discover non-default service, chart and writable mount declarations."""
    root = _checkout(tmp_path / "example", "corbusier")
    manifest = root / ".khufu.toml"
    source = manifest.read_text(encoding="utf-8")
    source = source.replace('database = "corbusier"', 'database = "records"')
    source = source.replace('owner = "corbusier"', 'owner = "writer"')
    source = source.replace('storage = "1Gi"', 'storage = "8Gi"')
    source = source.replace("instances = 1", "instances = 3")
    source = source.replace('"image.', '"worker.image.')
    storage = """
[storage]
persistence_required = true
writable_paths = ["/var/data", "/srv/state"]
"""
    manifest.write_text(source + storage, encoding="utf-8")
    model = discover(Checkout(root))
    assert model.postgres is not None, "Missing database"
    assert model.postgres.database == "records", "Wrong database"
    assert model.postgres.owner == "writer", "Wrong owner"
    assert model.postgres.storage == "8Gi", "Wrong allocation"
    assert model.postgres.instances == 3, "Wrong instance count"
    assert model.storage.persistence_required is True, "Lost persistence"
    assert model.storage.writable_paths == ("/var/data", "/srv/state"), "Mount order"
    bindings = model.chart.bindings
    assert bindings.image_repository == "worker.image.repository", "Wrong repository"
    assert bindings.image_tag == "worker.image.tag", "Wrong tag"
    assert bindings.image_pull_policy == "worker.image.pullPolicy", "Wrong pull policy"
