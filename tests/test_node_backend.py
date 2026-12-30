"""Private, local Podman observations with inert worker inputs."""

import asyncio
import dataclasses as dc
import json
import os
import typing as typ
from unittest import mock

import cmd_mox
import hypothesis
import pytest
from hypothesis import strategies as st
from pytest_bdd import given, parsers, scenarios, then, when

from khufu.adapters.commands import node_backend as backend
from khufu.adapters.commands import node_inspection
from khufu.adapters.commands.worker_inputs import Account, Worker, worker_environment
from khufu.domain import bootstrap, environment

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from pathlib import Path

scenarios("features/node_backend.feature")


@dc.dataclass(frozen=True, slots=True)
class Store:
    """Controlled home and runtime directories."""

    worker: Worker
    graph: Path
    run: Path

    @property
    def output(self) -> str:
        """Matching local projection."""
        return json.dumps([True, str(self.graph), str(self.run), "overlay"]) + "\n"


@pytest.fixture
def store(tmp_path: Path) -> cabc.Iterator[Store]:
    """Exercise real directory checks without using the operator's store.

    Yields
    ------
    Store
        Disposable root directories and a worker account.
    """
    account = Account(os.geteuid(), "observer", str(tmp_path))
    env = worker_environment(account)
    worker = Worker(account, env, env["PATH"], "linux/amd64")
    graph = tmp_path / ".local/share/containers/storage"
    run = tmp_path / "runtime/containers"
    for path in (graph, run):
        path.mkdir(mode=0o700, parents=True)
    with (
        mock.patch.object(backend, "current_worker", return_value=worker),
        mock.patch.object(backend, "identities", return_value=()),
        mock.patch.object(node_inspection, "current_worker", return_value=worker),
        mock.patch.object(node_inspection, "identities", return_value=()),
        mock.patch.object(backend, "local_engine", return_value=True),
        mock.patch.object(backend, "default_storage", return_value=True),
        mock.patch.object(backend, "active_store", return_value=True),
        mock.patch.object(backend, "_runtime", return_value=run.parent),
    ):
        yield Store(worker, graph, run)


def _observe(name: str = "episodic") -> bootstrap.Backend:
    """Run the same observation for either packaged request.

    Returns
    -------
    bootstrap.Backend
        The independently observed backend.
    """
    return asyncio.run(backend.inspect_backend(environment.candidate(name)))


@pytest.mark.parametrize("fault", ["ok", "stderr", "exit", "overflow"])
def test_query(store: Store, fault: str, capfd: pytest.CaptureFixture[str]) -> None:
    """Require one bounded query with no inherited remote selector."""
    output = store.output + (" " * 17000 if fault == "overflow" else "")
    with (
        mock.patch.dict(os.environ, dict(store.worker.environment), clear=True),
        cmd_mox.CmdMox() as mox,
    ):
        podman = mox.mock("podman")
        podman.runs(
            lambda _: (
                output,
                "canary" if fault == "stderr" else "",
                int(fault == "exit"),
            )
        )
        mox.replay()
        if fault == "ok":
            observed = _observe()
            bootstrap.require_origin(
                bootstrap.Origin(observed, absent=True, created_container="1" * 64)
            )
            assert observed.uid == store.worker.account.uid, "Wrong owner"
            assert observed.connection != observed.storage, "Lost domain separation"
        else:
            with pytest.raises(bootstrap.TargetMismatchError):
                _observe()
    (call,) = podman.invocations
    assert tuple(call.args) == (
        "--remote=false",
        "info",
        "--format",
        (
            "[{{.Host.Security.Rootless}},{{json .Store.GraphRoot}},"
            "{{json .Store.RunRoot}},{{json .Store.GraphDriverName}}]"
        ),
    ), "Unbounded or remote query"
    for key in ("HOME", "USER", "XDG_RUNTIME_DIR", "DBUS_SESSION_BUS_ADDRESS"):
        assert call.env[key] == store.worker.environment[key], "Changed worker input"
    assert "CONTAINER_HOST" not in call.env, "Remote selector propagated"
    assert "canary" not in repr(capfd.readouterr()), "Leaked child output"


def test_changed_capture_worker(store: Store) -> None:
    """Refuse a platform change before constructing the Podman command."""
    changed = dc.replace(store.worker, platform="unsupported")
    with (
        mock.patch.object(node_inspection, "current_worker", return_value=changed),
        mock.patch.object(
            backend, "_podman", side_effect=AssertionError("Premature command")
        ) as command,
        pytest.raises(bootstrap.TargetMismatchError),
    ):
        _observe()
    command.assert_not_called()


@pytest.mark.parametrize("check", ["local_engine", "default_storage", "active_store"])
@pytest.mark.parametrize("decision", [None, False])
def test_preconditions(store: Store, check: str, *, decision: bool | None) -> None:
    """Never start Podman with unknown or negative admission."""
    with (
        mock.patch.object(backend, check, return_value=decision),
        cmd_mox.CmdMox() as mox,
    ):
        podman = mox.mock("podman").times(0)
        mox.replay()
        with pytest.raises(bootstrap.TargetMismatchError):
            _observe()
    assert not podman.invocations, "Activated a rejected store"


@pytest.mark.parametrize(
    "fault", ["selector", "platform", "missing", "mode", "redirect"]
)
def test_before_capture(store: Store, fault: str) -> None:
    """Fail closed before invoking a process."""
    worker = store.worker
    match fault:
        case "selector":
            worker = dc.replace(
                worker, environment={**worker.environment, "CONTAINER_HOST": "canary"}
            )
        case "platform":
            worker = dc.replace(worker, platform="unsupported")
        case "mode":
            store.graph.chmod(0o750)
        case "missing" | "redirect":
            store.run.rmdir()
            if fault == "redirect":
                store.run.symlink_to(store.graph)
    with (
        mock.patch.object(backend, "current_worker", return_value=worker),
        mock.patch.object(backend, "_capture") as capture,
        pytest.raises(bootstrap.TargetMismatchError),
    ):
        _observe()
    capture.assert_not_awaited()


@pytest.mark.parametrize("fault", ["graph", "run", "tool", "admission", "timestamp"])
def test_revalidation(store: Store, fault: str) -> None:
    """Replacing a directory without changing the projection invalidates it."""

    def sample() -> str:
        """Model a change while the child runs.

        Returns
        -------
        str
            Unchanged output for the original paths.
        """
        if fault in {"graph", "run"}:
            path = getattr(store, fault)
            path.rename(path.with_suffix(".old"))
            path.mkdir(mode=0o700)
        if fault == "timestamp":
            os.utime(store.graph, (1, 1))
        return store.output

    with (
        mock.patch.object(backend, "_capture", side_effect=lambda *_: sample()),
        mock.patch.object(
            backend, "identities", side_effect=[(), (1,) if fault == "tool" else ()]
        ),
        mock.patch.object(
            backend, "active_store", side_effect=[True, fault != "admission"]
        ),
    ):
        if fault == "timestamp":
            assert _observe().local_rootless, "Timestamps must not affect ownership"
        else:
            with pytest.raises(bootstrap.TargetMismatchError):
                _observe()


@pytest.mark.parametrize("error", [TimeoutError, OSError, asyncio.CancelledError])
def test_interrupt(store: Store, error: type[BaseException]) -> None:
    """Refuse transport errors and preserve cancellation."""
    expected = (
        asyncio.CancelledError
        if error is asyncio.CancelledError
        else bootstrap.TargetMismatchError
    )
    with (
        mock.patch.object(backend, "_capture", side_effect=error),
        pytest.raises(expected),
    ):
        _observe()


@pytest.mark.parametrize("bad", ["", "{}", "[]", "canary", "[" * 2000, "null", "[] []"])
def test_malformed(store: Store, bad: str) -> None:
    """Malformed projections never become public diagnostics."""
    with (
        mock.patch.object(backend, "_capture", return_value=bad),
        pytest.raises(bootstrap.TargetMismatchError) as caught,
    ):
        _observe()
    assert "canary" not in str(caught.value), "Exposed malformed input"


@hypothesis.given(
    st.integers(0, 4), st.one_of(st.none(), st.just(1), st.text(max_size=20))
)
def test_shape(index: int, replacement: str | int | None) -> None:
    """A changed or extra field cannot match a legitimate observation."""
    fields: list[object] = [True, "/graph", "/run", "overlay"]
    fields[index : index + 1] = [replacement]
    if json.dumps(fields) != '[true, "/graph", "/run", "overlay"]':
        assert not backend._matches(json.dumps(fields), "/graph", "/run"), (
            "Accepted changed projection"
        )


@hypothesis.given(st.integers(1, 2**63), st.integers(1, 2**63))
def test_encoding(device: int, inode: int) -> None:
    """Directory coordinates are stable, ordered and bound to the owner."""
    root = backend.Root("/graph", device, inode)
    original = backend._fingerprint("storage", 1, root, "overlay")
    assert original == backend._fingerprint(
        "storage", 1, dc.replace(root), "overlay"
    ), "Unstable digest"
    for changed in (
        dc.replace(root, device=device + 1),
        dc.replace(root, inode=inode + 1),
        dc.replace(root, path="/other"),
    ):
        assert original != backend._fingerprint("storage", 1, changed, "overlay"), (
            "Lost directory identity"
        )
    assert original != backend._fingerprint("storage", 2, root, "overlay"), "Lost owner"


@given(parsers.parse("a warm backend for {name}"), target_fixture="initial")
def initial_backend(store: Store, name: str) -> tuple[str, bootstrap.Backend]:
    """Bind the first successful observation to the consumer.

    Returns
    -------
    tuple[str, bootstrap.Backend]
        The request name and baseline identity.
    """
    with mock.patch.object(backend, "_capture", return_value=store.output):
        return name, _observe(name)


@when("the runtime directory is replaced")
def replace_runtime(store: Store) -> None:
    """Keep the original inode allocated while recreating the same path."""
    store.run.rename(store.run.with_suffix(".old"))
    store.run.mkdir(mode=0o700)


@then("only the connection fingerprint changes")
def changed_connection(store: Store, initial: tuple[str, bootstrap.Backend]) -> None:
    """Confirm both projections succeeded and the relevant identity changed."""
    name, previous = initial
    with mock.patch.object(backend, "_capture", return_value=store.output):
        current = _observe(name)
    assert current.storage == previous.storage, "Changed unrelated storage"
    assert current.connection != previous.connection, "Missed replacement"


@pytest.mark.parametrize(
    "change", ["rootful", "redirect", "driver", "duplicate", "extra"]
)
def test_changed_projection(store: Store, change: str) -> None:
    """A complete but redirected projection must fail in the observation."""
    fields = json.loads(store.output)
    if change == "extra":
        fields.append("canary")
    else:
        index, replacement = {
            "rootful": (0, False),
            "redirect": (1, "/canary"),
            "duplicate": (2, fields[1]),
            "driver": (3, "vfs"),
        }[change]
        fields[index] = replacement
    with (
        mock.patch.object(
            backend, "_capture", return_value=json.dumps(fields)
        ) as capture,
        pytest.raises(bootstrap.TargetMismatchError),
    ):
        _observe()
    capture.assert_awaited_once()


def test_foreign_directory(store: Store) -> None:
    """An otherwise private directory cannot belong to a different UID."""
    with pytest.raises(ValueError, match="Unsafe storage directory"):
        backend._root(store.graph, store.worker.account.uid + 1)


def test_runtime_default() -> None:
    """The worker account selects the runtime path without the caller's XDG values."""
    account = Account(1001, "observer", "/home/observer")
    env = worker_environment(account)
    worker = Worker(account, env, env["PATH"], "linux/amd64")
    assert str(backend._runtime(worker)) == "/run/user/1001", "Unexpected runtime base"
