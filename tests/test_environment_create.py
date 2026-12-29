"""Check the frozen platform inputs used by admission and cluster creation.

Compare the environment domain's canonical representation with an independent
baseline. Exercise creation.create through intercepted kind commands to expose
argument, stdin, cancellation and diagnostic regressions without a cluster.
"""

import asyncio
import dataclasses as dc
import hashlib
import json
import os
import typing as typ
from unittest import mock

import pytest
from cmd_mox import CmdMox
from hypothesis import example, given
from hypothesis import strategies as st

from khufu.adapters.commands import ClusterTarget, creation, creation_host
from khufu.adapters.commands.worker_inputs import Account, Worker, worker_environment
from khufu.domain import environment
from khufu.domain.preflight import assess

if typ.TYPE_CHECKING:
    from pathlib import Path

    from khufu.domain.preflight import Readings

NODE = (
    "docker.io/kindest/node:v1.36.1@sha256:"
    "3489c7674813ba5d8b1a9977baea8a6e553784dab7b84759d1014dbd78f7ebd5"
)
CONFIG: dict[str, object] = {
    "kind": "Cluster",
    "apiVersion": "kind.x-k8s.io/v1alpha4",
    "nodes": [{"role": "control-plane"}],
}
NETWORK = json.loads(
    '{"apiServerAddress":"127.0.0.1","apiServerPort":0,"disableDefaultCNI":false,'
    '"dnsSearch":[],"ipFamily":"ipv4","kubeProxyMode":"iptables",'
    '"podSubnet":"10.244.0.0/16","serviceSubnet":"10.96.0.0/16"}'
)
TOOLS = {
    "KIND_VERSION": "0.32.0",
    "PODMAN_VERSION": "5.8.2",
    "HELM_VERSION": "4.1.1",
    "KUBECTL_VERSION": "1.36.2",
}
PRIVATE = "/private/with spaces/config"


def _facts() -> Readings:
    """Supply complete observations independently of command interception.

    Returns
    -------
    Readings
        A complete local user session with the tools available.
    """
    readings: Readings = dict.fromkeys(
        (f.code.removesuffix("_UNAVAILABLE") for f in assess({})), True
    )
    readings.update(TOOLS)
    return readings


def _request() -> environment.Creation:
    """Resolve the witnessed baseline.

    Returns
    -------
    environment.Creation
        The local immutable request.
    """
    return environment.freeze("preview", TOOLS, "linux/amd64", CONFIG)


@given(st.permutations(tuple(CONFIG)))
def test_equivalent(keys: list[str]) -> None:
    """Explicit defaults and reordered mappings give identical evidence."""
    config = {key: CONFIG[key] for key in keys}
    config["networking"] = NETWORK
    other = environment.freeze("second", TOOLS, "linux/amd64", config)
    request = _request()
    assert request.fingerprint == other.fingerprint, "Identity polluted the platform"
    assert request.configuration == other.configuration, "Unstable effective JSON"
    assert request.configuration == json.dumps(
        config, sort_keys=True, separators=(",", ":")
    ), "Canonical bytes drifted"
    encoded = json.loads(request.encoding)
    assert encoded["node"] == NODE, "Missing node digest"
    assert encoded["configuration"] == config, "Missing normalized configuration"
    assert hashlib.sha256(request.encoding).hexdigest() == request.fingerprint, "Hash"


@pytest.mark.parametrize("name", ["", "--help", "x/y", "a\n", "☃", "x-", "a" * 50])
def test_bad_names(name: str) -> None:
    """A generated node name must fit one DNS label."""
    with pytest.raises(ValueError, match="identifier"):
        environment.freeze(name, TOOLS, "linux/amd64", CONFIG)


@pytest.mark.parametrize("tool", TOOLS)
def test_missing_or_changed(tool: str) -> None:
    """Neither missing pins nor mismatched tool versions are admissible."""
    changed = dict(TOOLS)
    del changed[tool]
    for observed in (changed, changed | {tool: "9.0.0"}):
        with pytest.raises(ValueError, match="platform"):
            environment.freeze("preview", observed, "linux/amd64", CONFIG)


@pytest.mark.parametrize(
    "override",
    [
        {"networking": {"apiServerAddress": "192.0.2.9"}},
        {"networking": None},
        {"provider": "docker"},
        {"nodes": [{"role": "control-plane", "image": "kindest/node:latest"}]},
        {"nodes": [{"role": "worker"}]},
        {"kind": "cluster"},
        {"apiVersion": False},
    ],
)
def test_invalid_config(override: dict[str, object]) -> None:
    """Unknown keys and remote endpoints cannot reach the command."""
    with pytest.raises(ValueError, match="configuration"):
        environment.freeze("preview", TOOLS, "linux/amd64", CONFIG | override)


def test_platform_drift() -> None:
    """A changed platform or truncated input must fail before submission."""
    with pytest.raises(ValueError, match="platform"):
        environment.freeze("preview", TOOLS, "linux/arm64", CONFIG)
    with (
        mock.patch.object(environment, "_CANDIDATE", b"{}"),
        pytest.raises(ValueError, match="digest"),
    ):
        _request()


@pytest.mark.parametrize(
    "key", ["KUBECONFIG", "CONTAINER_HOST", "KIND_EXPERIMENTAL_PROVIDER", "PRIVATE_KEY"]
)
def test_worker_environment(key: str) -> None:
    """Refuse an inherited override before constructing the pipeline."""
    with (
        mock.patch.dict(os.environ, {key: "canary"}, clear=True),
        pytest.raises(ValueError, match="environment"),
    ):
        asyncio.run(creation.create(_request(), PRIVATE))


@pytest.mark.parametrize("status", [0, 7])
def test_run(status: int, capfd: pytest.CaptureFixture[str]) -> None:
    """Intercept the exact command, literal path, provider and input."""
    config = CONFIG | {"networking": NETWORK}
    payload = json.dumps(config, separators=(",", ":"), sort_keys=True)
    argv = (
        "create",
        "cluster",
        "--name",
        "preview",
        "--config",
        "-",
        "--wait",
        "180s",
        "--image",
        NODE,
        "--kubeconfig",
        PRIVATE,
        "--retain",
    )
    with CmdMox() as mox:
        kind = (
            mox
            .mock("kind")
            .with_args(*argv)
            .with_stdin(payload)
            .returns(
                stderr="private-canary",
                exit_code=status,
            )
        )
        mox.replay()
        keys = {"PATH", "CMOX_IPC_SOCKET", "CMOX_IPC_TIMEOUT"}
        controlled = {key: os.environ[key] for key in keys}
        result = _controlled_run(controlled)
    assert len(kind.invocations) == 1, "No observed command"
    call = kind.invocations[0]
    assert call.env.get("KIND_EXPERIMENTAL_PROVIDER") == "podman", "Provider drift"
    assert tuple(call.args) == argv, "Wrong command vector"
    assert call.stdin == payload, "Unexpected kind configuration"
    assert result == status, "Lost exit status"
    assert "private-canary" not in repr(capfd.readouterr()), "Leaked diagnostic"


def test_stale_request() -> None:
    """Rehydration refuses a modified digest, node pin or endpoint."""
    request = _request()
    with pytest.raises(ValueError, match="platform"):
        dc.replace(request, platform_digest="0" * 64)
    with pytest.raises(ValueError, match="platform"):
        dc.replace(request, node="kindest/node:latest")
    with pytest.raises(ValueError, match="configuration"):
        dc.replace(
            request,
            configuration=request.configuration.replace("127.0.0.1", "192.0.2.1"),
        )


def test_material_drift() -> None:
    """A later qualification of changed bytes must invalidate old fingerprints."""
    request = _request()
    data = json.loads(environment._CANDIDATE)
    for field in ("helm", "node"):
        changed = json.dumps(
            data | {field: data[field][:-1] + "0"},
            sort_keys=True,
            separators=(",", ":"),
        ).encode()
        digest = hashlib.sha256(changed).hexdigest()
        with (
            mock.patch.object(environment, "_DIGEST", digest),
            mock.patch.object(environment, "_CANDIDATE", changed),
        ):
            new = environment.freeze(
                "preview",
                TOOLS | {"HELM_VERSION": json.loads(changed)["helm"]},
                "linux/amd64",
                CONFIG,
            )
        assert new.encoding != request.encoding, "Ignored material drift"
        assert new.fingerprint != request.fingerprint, "Ignored platform changes"


@pytest.mark.parametrize("cancel", [True, False])
def test_interrupt(tmp_path: Path, *, cancel: bool) -> None:
    """An interrupted operation reaps its child and propagates uncertainty."""
    child = tmp_path / "kind"
    pid = tmp_path / "pid"
    child.write_text('#!/bin/sh\necho $$ > "$HOME/pid"\nexec /usr/bin/sleep 20\n')
    child.chmod(0o700)
    (tmp_path / "printf").symlink_to("/usr/bin/printf")

    async def interrupt() -> None:
        """Observe launch before cancellation so startup failure cannot pass."""
        task = asyncio.create_task(creation.create(_request(), PRIVATE))
        async with asyncio.timeout(3):
            for _ in range(150):
                if pid.exists():
                    break
                await asyncio.sleep(0.01)
            assert pid.exists(), "Child never launched"
            if cancel:
                task.cancel()
            with pytest.raises(asyncio.CancelledError if cancel else TimeoutError):
                await task

    with (
        mock.patch.dict(
            os.environ,
            {"PATH": str(tmp_path), "HOME": str(tmp_path), "LC_CTYPE": "C.UTF-8"},
            clear=True,
        ),
        mock.patch.object(creation, "_DEADLINE", 1),
        mock.patch.object(creation, "probe_and_revalidate"),
    ):
        asyncio.run(interrupt())
    with pytest.raises(ProcessLookupError):
        os.kill(int(pid.read_text()), 0)


def test_configuration_drift() -> None:
    """A later topology revision binds node sequence and effective defaults."""
    first = _request()
    nodes = [{"role": "control-plane"}, {"role": "worker"}]
    expanded = json.loads(first.configuration) | {"nodes": nodes}
    reordered = expanded | {"nodes": list(reversed(nodes))}
    with mock.patch.object(
        environment,
        "_BASELINE",
        json.dumps(expanded, sort_keys=True, separators=(",", ":")),
    ):
        second = environment.freeze("preview", TOOLS, "linux/amd64", expanded)
    with mock.patch.object(
        environment,
        "_BASELINE",
        json.dumps(reordered, sort_keys=True, separators=(",", ":")),
    ):
        third = environment.freeze("preview", TOOLS, "linux/amd64", reordered)
    assert len({first.encoding, second.encoding, third.encoding}) == 3, (
        "Ignored node order"
    )


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("dnsSearch", ["foreign.test"]),
        ("dnsSearch", None),
        ("ipFamily", "dual"),
        ("kubeProxyMode", "ipvs"),
        ("podSubnet", "10.99.0.0/16"),
        ("serviceSubnet", "10.98.0.0/16"),
        ("apiServerPort", False),
        ("disableDefaultCNI", 0),
        ("unknown", True),
    ],
)
def test_network_overrides(key: str, value: object) -> None:
    """Reject an unsupported default or an ambiguous scalar type."""
    config = CONFIG | {"networking": {key: value}}
    with pytest.raises(ValueError, match="configuration"):
        environment.freeze("preview", TOOLS, "linux/amd64", config)


def test_partial_defaults() -> None:
    """Partial explicit settings expand to the full effective configuration."""
    config = CONFIG | {"networking": {"ipFamily": "ipv4", "dnsSearch": []}}
    assert environment.freeze("preview", TOOLS, "linux/amd64", config) == _request(), (
        "Default changed"
    )


@given(
    st.text(alphabet="abcdefghijklmnopqrstuvwxyz0123456789-", min_size=1, max_size=55)
    | st.text(max_size=70)
)
@example("a")
@example("a" * 49)
@example("a" * 50)
@example("UPPER")
@example("leading\x00")
@example("-x")
@example("x-")
def test_identifier_limits(name: str) -> None:
    """Check that the label leaves room for the control-plane suffix."""
    max_label = 63
    accepted = all((
        len(name + "-control-plane") <= max_label,
        not name.startswith("-"),
        not name.endswith("-"),
        name.isascii(),
        name.replace("-", "").isalnum(),
        name.lower() == name,
    ))
    if not accepted:
        with pytest.raises(environment.InvalidEnvironmentError, match="identifier"):
            environment.freeze(name, TOOLS, "linux/amd64", CONFIG)
    else:
        request = environment.freeze(name, TOOLS, "linux/amd64", CONFIG)
        assert request.environment_id == name, "Rewrote a valid identifier"


def test_untyped_request() -> None:
    """Prevent structurally similar caller data from entering the adapter."""
    payload: typ.Any = dc.asdict(_request())
    with (
        mock.patch.object(creation, "current_worker") as verify,
        pytest.raises(ValueError, match="request"),
    ):
        asyncio.run(creation.create(payload, PRIVATE))
    verify.assert_not_called()


def _controlled_run(controlled: dict[str, str]) -> int:
    """Supply controlled worker readings and allow only the intercepted command.

    Returns
    -------
    int
        The actual pipeline exit.
    """
    account = Account(1000, "alice", "/home/alice")
    env = worker_environment(account)
    worker = Worker(account, env, env["PATH"], "linux/amd64")
    probe = mock.AsyncMock(return_value=_facts())
    target = ClusterTarget(PRIVATE, "kind-preview")
    with (
        mock.patch.dict(os.environ, controlled, clear=True),
        mock.patch.object(creation_host, "identities", return_value=()),
    ):
        result = asyncio.run(creation._create(_request(), target, worker, probe))
    probe.assert_awaited_once_with(worker)
    return result
