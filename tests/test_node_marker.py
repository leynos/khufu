"""Cross-check the node-admin observation against a separate private client."""

import asyncio
import dataclasses as dc
import os
import pathlib
from unittest import mock

import pytest
from cmd_mox import CmdMox

from khufu.adapters.commands import ClusterTarget, node_inspection, node_marker
from khufu.domain import bootstrap, environment
from khufu.schemas.envelope import Failure
from tests import test_node_admin as admin
from tests import test_node_ca as ca
from tests import test_node_inspection as node

_OTHER = admin._UID[:-1] + "2"
_READS = (*admin._READS, admin._UID)


def _observe(
    target: ClusterTarget,
    name: str = "episodic",
    inherited: dict[str, str] | None = None,
) -> tuple[bootstrap.Administrator, bootstrap.Client] | Failure:
    """Acquire one independent pair.

    Returns
    -------
    tuple | Failure
        Only public observations or a selection failure.
    """
    return asyncio.run(
        node_marker.inspect_markers(
            environment.candidate(name), node._ORIGIN, target, inherited or {}
        )
    )


@pytest.mark.parametrize(
    ("name", "diagnostic", "status"),
    [
        ("ghillie", "", 0),
        ("episodic", "", 0),
        ("episodic", "foreign", 0),
        ("ghillie", "", 1),
    ],
)
def test_commands(
    tmp_path: pathlib.Path, name: str, diagnostic: str, status: int
) -> None:
    """Use a separate executable after the last node query."""
    selected = ca._target(tmp_path, name)
    replies = iter(_READS)
    with (
        mock.patch.dict(
            os.environ, {"HOME": str(tmp_path), "PATH": "/usr/bin:/bin"}, clear=True
        ),
        mock.patch.object(node_inspection, "identities", return_value=()) as tools,
        mock.patch.object(
            node_inspection, "current_worker", return_value=node._worker()
        ) as workers,
        CmdMox() as mox,
    ):
        podman = mox.mock("podman")
        podman.times(len(_READS)).runs(lambda _: (next(replies), "", 0))
        client = mox.mock("kubectl").returns(
            stdout=admin._UID, stderr=diagnostic, exit_code=status
        )
        mox.replay()
        if diagnostic or status:
            with pytest.raises(bootstrap.TargetMismatchError) as caught:
                _observe(selected, name)
            assert str(caught.value.__cause__) == ("status" if status else "stderr"), (
                "Wrong client refusal"
            )
        else:
            marker = bootstrap.Marker(ca._DIGEST, admin._UID)
            expected = (
                bootstrap.Administrator(node._CONTAINER, marker),
                bootstrap.Client(selected.context, "https://127.0.0.1:39121", marker),
            )
            assert _observe(selected, name, {"PRIVATE": "foreign"}) == expected, (
                "Wrong observations"
            )
    admin.assert_worker_checks(workers, tools, 6)
    assert len(podman.invocations) == 5, "Missing admin read"
    (call,) = client.invocations
    expected_args = (
        "get",
        "namespace",
        "kube-system",
        "--kubeconfig",
        selected.kubeconfig,
        "--context",
        selected.context,
        "--request-timeout=3s",
        "--output",
        "jsonpath={.metadata.uid}",
    )
    assert tuple(call.args) == expected_args, "Unexpected client query"
    assert not {"PRIVATE", "KUBECONFIG", "HELM_KUBECONTEXT"}.intersection(call.env), (
        "Inherited selectors"
    )


def _replace(target: ClusterTarget, change: str) -> None:
    """Substitute the recorded name or edit the original inode."""
    path = pathlib.Path(target.kubeconfig)
    match change:
        case "mode":
            path.chmod(0o644)
        case "identity":
            other = path.with_name("new")
            other.write_bytes(path.read_bytes())
            other.chmod(0o600)
            other.replace(path)
        case "endpoint":
            path.write_bytes(path.read_bytes().replace(b"39121", b"39122"))
        case _:
            path.write_bytes(ca._client(target.context, ca._SECOND))


@pytest.mark.parametrize("when", ["admin", "client"])
@pytest.mark.parametrize("change", ["identity", "endpoint", "ca", "mode"])
def test_swap(tmp_path: pathlib.Path, when: str, change: str) -> None:
    """Change one input during an external read, including identical bytes."""
    target = ca._target(tmp_path)
    values = iter(_READS)

    def probe(*_args: object) -> str:
        """Inject replacement only at the admin boundary.

        Returns
        -------
        str
            Next protocol response.
        """
        value = next(values)
        if when == "admin" and value == admin._UID:
            _replace(target, change)
        return value

    def query(*_args: object) -> str:
        """Replace the file while returning an otherwise valid UID.

        Returns
        -------
        str
            Expected control UID.
        """
        if when == "client":
            _replace(target, change)
        return admin._UID

    with (
        mock.patch.object(node_inspection, "_read", side_effect=probe) as read,
        mock.patch.object(node_marker, "_query", side_effect=query) as client,
        pytest.raises(bootstrap.TargetMismatchError),
    ):
        _observe(target)
    assert read.await_count == 5, "Admin path missing"
    assert client.await_count == int(when == "client"), "Wrong query boundary"


@pytest.mark.parametrize(
    "response",
    [
        _OTHER,
        "",
        admin._UID + "\n",
        "foreign" * 3000,
        TimeoutError("foreign"),
        asyncio.CancelledError(),
    ],
)
def test_repeat(tmp_path: pathlib.Path, response: str | BaseException) -> None:
    """Require a fresh client UID even after a successful pair."""
    target = ca._target(tmp_path)
    error = (
        asyncio.CancelledError
        if isinstance(response, asyncio.CancelledError)
        else bootstrap.TargetMismatchError
    )
    with (
        mock.patch.object(node_inspection, "_read", side_effect=_READS * 2) as read,
        mock.patch.object(
            node_marker, "_query", side_effect=[admin._UID, response]
        ) as client,
    ):
        assert isinstance(_observe(target), tuple), "No control"
        with pytest.raises(error) as caught:
            _observe(target)
    assert read.await_count == 10, "Admin cached"
    assert client.await_count == 2, "Client cached"
    assert "foreign" not in str(caught.value), "Private input leaked"
    assert caught.value.__context__ is None, "Raw exception retained"


def test_selection(tmp_path: pathlib.Path) -> None:
    """Refuse broken private files and ambient selection before every effect."""
    target = ca._target(tmp_path)
    with mock.patch.object(node_inspection, "_read") as read:
        for key in ("KUBECONFIG", "HELM_KUBECONTEXT"):
            assert isinstance(_observe(target, inherited={key: "foreign"}), Failure), (
                "Accepted override"
            )
        pathlib.Path(target.kubeconfig).chmod(0o644)
        assert isinstance(_observe(target), Failure), "Accepted unsafe file"
        read.assert_not_called()


def test_worker(tmp_path: pathlib.Path) -> None:
    """A changed worker cannot start the private query."""
    target = ca._target(tmp_path)
    worker = dc.replace(node._worker(), platform="linux/arm64")
    with (
        mock.patch.object(node_inspection, "_read", side_effect=_READS) as read,
        mock.patch.object(
            node_inspection, "current_worker", return_value=worker
        ) as lookup,
        mock.patch.object(node_inspection, "identities", return_value=()) as tools,
        mock.patch.object(
            node_marker,
            "namespace_query",
            side_effect=AssertionError("Unexpected client dispatch"),
        ) as capture,
        pytest.raises(bootstrap.TargetMismatchError) as caught,
    ):
        _observe(target)
    assert read.await_count == 5, "Missing preflight"
    lookup.assert_called_once()
    assert str(caught.value.__cause__) == "worker", "Wrong worker refusal"
    tools.assert_not_called()
    capture.assert_not_called()


@pytest.mark.parametrize("field", ["device", "inode", "size", "modified", "changed"])
def test_one_field(tmp_path: pathlib.Path, field: str) -> None:
    """Isolate a single changed metadata field without a public field change."""
    target = ca._target(tmp_path)
    selector = node_marker.private_kubeconfig
    stamp = selector.select_stamp(target, {}, context=target.context)
    assert not isinstance(stamp, Failure), "Missing control"
    changed = dc.replace(stamp, **{field: getattr(stamp, field) + 1})
    with (
        mock.patch.object(
            selector, "select_stamp", side_effect=[stamp, changed, stamp]
        ),
        mock.patch.object(node_inspection, "_read", side_effect=_READS),
        mock.patch.object(node_marker, "_query", return_value=admin._UID) as query,
        pytest.raises(bootstrap.TargetMismatchError),
    ):
        _observe(target)
    query.assert_not_called()


def test_ca_agreement() -> None:
    """Equal namespace UIDs do not compensate for disagreement about the CA."""
    observed = bootstrap.Administrator(
        node._CONTAINER, bootstrap.Marker(ca._DIGEST, admin._UID)
    )
    client = bootstrap.Client(
        "kind-episodic",
        "https://127.0.0.1:39121",
        bootstrap.Marker("0" * 64, admin._UID),
    )
    with pytest.raises(bootstrap.TargetMismatchError):
        bootstrap.require_markers(observed, client)
