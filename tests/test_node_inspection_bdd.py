"""Exercise public node inspection through a mocked podman executable.

Only the worker lookup and tool check are replaced, because a test runner is
not a supervised worker. Command construction, the child process, bounded
capture, decoding and comparison are the production code.
"""

import asyncio
import os
import typing as typ
from unittest import mock

import cmd_mox
import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from khufu.adapters.commands import node_inspection as node
from khufu.domain import environment
from khufu.domain.bootstrap import TargetMismatchError
from tests import node_fixture as fixture

if typ.TYPE_CHECKING:
    from khufu.adapters.commands.worker_inputs import Worker

# Pytest-bdd evaluates step annotations, and these aliases resolve lazily.
type _Workers = list[Worker]
type _Queries = list[tuple[str, ...]]
type _Reply = tuple[str, str, int]
type _Outcome = node.NodeFacts | TargetMismatchError

scenarios("features/node_inspection.feature")

_FAULTS: dict[str, list[_Reply]] = {
    "a failed status": [(fixture.FIRST, "", 1)],
    "an error message": [(fixture.FIRST, "private", 0)],
    "another container": [
        (fixture.FIRST.replace(fixture.CONTAINER, fixture.CONFIG), "", 0)
    ],
    # Keep the JSON valid so that only the transport bound rejects it.
    "an oversized image": [
        (fixture.FIRST, "", 0),
        (fixture.IMAGE[:-1].ljust(16384) + "\n", "", 0),
    ],
    "a removed container": [("", "private: no such container", 125)],
}


@pytest.fixture
def workers() -> _Workers:
    """Supply the worker observed before each read.

    Returns
    -------
    _Workers
        Two identical supervised workers.
    """
    return [fixture.worker(), fixture.worker()]


@pytest.fixture
def queries() -> _Queries:
    """Collect the arguments of every podman process.

    Returns
    -------
    _Queries
        Empty until the inspection runs.
    """
    return []


@given(
    "Podman reports the attributed container and its image", target_fixture="replies"
)
def matching() -> list[_Reply]:
    """Answer both queries with consistent evidence.

    Returns
    -------
    list[_Reply]
        Standard output, standard error and status for each process.
    """
    return [(fixture.FIRST, "", 0), (fixture.IMAGE, "", 0)]


@given(parsers.parse("Podman answers with {fault}"), target_fixture="replies")
def faulty(fault: str) -> list[_Reply]:
    """Select one uncertain answer.

    Returns
    -------
    list[_Reply]
        Standard output, standard error and status for each process.
    """
    return _FAULTS[fault]


@given("the worker account changes after the first read")
def changed(workers: _Workers) -> None:
    """Replace the second worker with another valid account."""
    workers[1] = fixture.worker(fixture.BACKEND.uid + 1)


@when("I inspect the created node", target_fixture="outcome")
def inspected(
    replies: list[_Reply],
    workers: _Workers,
    queries: _Queries,
    capfd: pytest.CaptureFixture[str],
) -> _Outcome:
    """Call the public function with podman replaced on the search path.

    Returns
    -------
    _Outcome
        The verified facts or the refusal.
    """
    remaining = list(replies)
    clean = {"HOME": "/home/observer", "PATH": "/usr/bin:/bin"}

    def answer(call: cmd_mox.Invocation) -> _Reply:
        """Record one process and give the next reply.

        Returns
        -------
        _Reply
            Standard output, standard error and status.
        """
        queries.append(tuple(call.args))
        return remaining.pop(0)

    with (
        mock.patch.dict(os.environ, clean, clear=True),
        mock.patch.object(node, "current_worker", side_effect=workers),
        mock.patch.object(node, "identities", return_value=()),
        cmd_mox.CmdMox() as mox,
    ):
        mox.stub("podman").runs(answer)
        mox.replay()
        outcome = _outcome()
    assert "private" not in "".join(capfd.readouterr()), "Leaked diagnostic"
    return outcome


def _outcome() -> _Outcome:
    """Run one inspection of the packaged candidate.

    Returns
    -------
    _Outcome
        The verified facts or the refusal.
    """
    try:
        return asyncio.run(
            node.inspect_node(environment.candidate("episodic"), fixture.ORIGIN)
        )
    except TargetMismatchError as error:
        return error


@then("the node facts carry the frozen repository pin")
def verified(outcome: _Outcome) -> None:
    """Require every observed identity and no inferred one."""
    expected = node.NodeFacts(
        fixture.CONTAINER, fixture.CONFIG, fixture.DIGEST, "linux/amd64", fixture.PIN
    )
    assert outcome == expected, "Projected incorrect identity"


@then("Podman received exactly the container and image queries")
def exact_queries(queries: _Queries) -> None:
    """Inspection must issue two reads and no other command."""
    assert queries == [fixture.CONTAINER_QUERY, fixture.IMAGE_QUERY], (
        "Unexpected command"
    )


@then(parsers.parse("the inspection is refused as {reason}"))
def refused(outcome: _Outcome, reason: str) -> None:
    """Expose the fixed category without any process output."""
    assert isinstance(outcome, TargetMismatchError), "Accepted uncertain evidence"
    assert str(outcome.__cause__) == reason, "Wrong refusal category"
    assert "private" not in repr(outcome), "Exposed process output"


@then(parsers.parse("Podman received {count:d} queries"))
def query_count(queries: _Queries, count: int) -> None:
    """Stop at the first refusal without a dependent or repeated read."""
    assert queries == [fixture.CONTAINER_QUERY, fixture.IMAGE_QUERY][:count], (
        "Unexpected query sequence"
    )
