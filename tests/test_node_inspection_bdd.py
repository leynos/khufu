"""Exercise public node inspection through a mocked podman executable.

Only the worker lookup and tool check are replaced, because a test runner is
not a supervised worker. Command construction, the child process, bounded
capture, decoding and comparison are the production code.
"""

import asyncio
import dataclasses as dc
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
type _Reply = tuple[str, str, int]
type _Outcome = node.NodeFacts | TargetMismatchError


@dc.dataclass(slots=True)
class _Record:
    """Hold the podman processes and the environment of their worker."""

    calls: list[cmd_mox.Invocation] = dc.field(default_factory=list)
    ambient: dict[str, str] = dc.field(default_factory=dict)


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
def record() -> _Record:
    """Collect every podman process.

    Returns
    -------
    _Record
        Empty until the inspection runs.
    """
    return _Record()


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
    record: _Record,
    capfd: pytest.CaptureFixture[str],
) -> _Outcome:
    """Call the public function with podman replaced on the search path.

    Returns
    -------
    _Outcome
        The verified facts or the refusal.
    """
    remaining = list(replies)
    supervised = dict(fixture.worker().environment)

    def answer(call: cmd_mox.Invocation) -> _Reply:
        """Record one process and give the next reply.

        Returns
        -------
        _Reply
            Standard output, standard error and status.
        """
        record.calls.append(call)
        return remaining.pop(0)

    with (
        mock.patch.dict(os.environ, supervised, clear=True),
        mock.patch.object(node, "current_worker", side_effect=workers),
        mock.patch.object(node, "identities", return_value=()),
        cmd_mox.CmdMox() as mox,
    ):
        mox.stub("podman").runs(answer)
        mox.replay()
        record.ambient.update(os.environ)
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


def _require_queries(calls: list[cmd_mox.Invocation], count: int) -> None:
    """Match the leading reads in order, and no other command."""
    expected = (fixture.CONTAINER_QUERY, fixture.IMAGE_QUERY)[:count]
    assert len(calls) == count, "Unexpected number of podman processes"
    for call, query in zip(calls, expected, strict=True):
        assert tuple(call.args) == query, "Unexpected podman query"


@then("Podman received exactly the container and image queries")
def exact_queries(record: _Record) -> None:
    """Inspection must issue two reads and no other command."""
    _require_queries(record.calls, 2)


@then("each Podman process received only the worker environment")
def exact_environment(record: _Record) -> None:
    """Both reads must inherit the supervised worker and add nothing.

    CmdMox adds its own variables and puts its shim directory first in PATH.
    """
    supervised = dict(fixture.worker().environment)
    inherited = {
        name: value
        for name, value in record.ambient.items()
        if not name.startswith("CMOX_")
    }
    shim, _, path = inherited["PATH"].partition(os.pathsep)
    assert shim, "Podman did not use the shim directory"
    assert inherited | {"PATH": path} == supervised, "Changed a worker value"
    for call in record.calls:
        assert call.env == record.ambient, "Changed the environment of a read"


@then(parsers.parse("the inspection is refused as {reason}"))
def refused(outcome: _Outcome, reason: str) -> None:
    """Expose the fixed category without any process output."""
    assert isinstance(outcome, TargetMismatchError), "Accepted uncertain evidence"
    assert str(outcome.__cause__) == reason, "Wrong refusal category"
    assert "private" not in repr(outcome), "Exposed process output"


@then(parsers.parse("Podman received {count:d} queries"))
def query_count(record: _Record, count: int) -> None:
    """Stop at the first refusal without a dependent or repeated read."""
    _require_queries(record.calls, count)
