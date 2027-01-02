"""Share attributed node evidence and a controlled Podman for inspection tests.

FakePodman replaces only the command factory that node_host.Host accepts. The
worker policy, transport, decoding and identity comparison stay real.
"""

import asyncio
import json
import typing as typ
from unittest import mock

import pytest

from khufu.adapters.commands import node_inspection as node
from khufu.adapters.commands.bounded import ByteSink
from khufu.adapters.commands.node_host import Host
from khufu.adapters.commands.worker_inputs import Account, Worker, worker_environment
from khufu.domain import bootstrap, environment

if typ.TYPE_CHECKING:
    import cuprum

CONTAINER = "c" * 64
CONFIG = "a" * 64
DIGEST = "sha256:" + "b" * 64
PIN = (
    "docker.io/kindest/node@sha256:"
    "3489c7674813ba5d8b1a9977baea8a6e553784dab7b84759d1014dbd78f7ebd5"
)
ALIAS = "localhost:5000/example/node@" + DIGEST
BACKEND = bootstrap.Backend(1000, "e" * 64, "d" * 64, local_rootless=True)
ORIGIN = bootstrap.Origin(BACKEND, absent=True, created_container=CONTAINER)
FIRST = f"{CONTAINER} {CONFIG} {DIGEST}\n"
SECOND = f"{CONFIG} {DIGEST} linux/amd64 "
IMAGE = SECOND + json.dumps([ALIAS, PIN]) + "\n"
CONTAINER_QUERY = (
    "--remote=false",
    "container",
    "inspect",
    "--format",
    "{{.Id}} {{.Image}} {{.ImageDigest}}",
    CONTAINER,
)
IMAGE_QUERY = (
    "--remote=false",
    "image",
    "inspect",
    "--format",
    "{{.Id}} {{.Digest}} {{.Os}}/{{.Architecture}} {{json .RepoDigests}}",
    CONFIG,
)


def worker(uid: int = BACKEND.uid) -> Worker:
    """Supply a supervised worker under the exact production policy.

    Returns
    -------
    Worker
        Explicit host selection independent of the test runner.
    """
    account = Account(uid, "observer", "/home/observer")
    derived = worker_environment(account)
    launched = derived | {"INVOCATION_ID": "f" * 32}
    return Worker(account, launched, derived["PATH"], "linux/amd64")


class FakePodman:
    """Answer commands in order and record the arguments of each one."""

    def __init__(self, *replies: str | BaseException) -> None:
        """For example, FakePodman(FIRST, IMAGE) answers one inspection."""
        self._replies = list(replies)
        self.commands: list[tuple[str, ...]] = []

    def __call__(self, *arguments: str) -> mock.Mock:
        """Build one command that gives the next reply.

        Returns
        -------
        mock.Mock
            A command exposing only the run method.
        """
        self.commands.append(arguments)
        reply = self._replies.pop(0)

        async def run(
            *, context: cuprum.ExecutionContext, capture: bool, echo: bool
        ) -> mock.Mock:
            """Write the reply through the bounded sink, or fail.

            Returns
            -------
            mock.Mock
                A successful process result.

            Raises
            ------
            AssertionError
                If the production code captures output without a bound.
            """
            await asyncio.sleep(0)
            if isinstance(reply, BaseException):
                raise reply
            sink = context.stdout_sink
            streamed = echo and not capture
            if not (streamed and isinstance(sink, ByteSink)):
                message = "Process output bypassed the bounded sink"
                raise AssertionError(message)
            sink.write(reply)
            return mock.Mock(exit_code=0, spec_set=["exit_code"])

        return mock.Mock(run=run, spec_set=["run"])


def inspect_with(
    host: Host, origin: bootstrap.Origin = ORIGIN, name: str = "episodic"
) -> node.NodeFacts:
    """Inspect the packaged candidate through an explicit host.

    Returns
    -------
    node.NodeFacts
        Only observations supported by the two reads.
    """
    return asyncio.run(node._inspect(environment.candidate(name), origin, host))


def inspect(
    podman: FakePodman, origin: bootstrap.Origin = ORIGIN, name: str = "episodic"
) -> node.NodeFacts:
    """Inspect through an unchanged worker and trusted tools.

    Returns
    -------
    node.NodeFacts
        Only observations supported by the two reads.
    """
    return inspect_with(Host(worker, mock.Mock(return_value=()), podman), origin, name)


def reject_image(second: str) -> None:
    """Require refusal only after both inspection commands have run.

    Raises
    ------
    AssertionError
        If the inspection stopped before it compared the image.
    """
    podman = FakePodman(FIRST, second)
    with pytest.raises(bootstrap.TargetMismatchError):
        inspect(podman)
    if podman.commands != [CONTAINER_QUERY, IMAGE_QUERY]:
        message = "Did not reach image comparison"
        raise AssertionError(message)
