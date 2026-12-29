"""Read only public Podman node facts for a supervised creation.

These projections cannot establish the platform manifest or authorize use.
"""

import asyncio
import dataclasses as dc
import json
import re
import typing as typ

import cuprum

from khufu.adapters.commands import _podman
from khufu.adapters.commands.creation import current_worker
from khufu.adapters.commands.creation_host import check_worker
from khufu.adapters.commands.creation_window import ByteSink
from khufu.adapters.commands.worker_tools import identities
from khufu.domain import bootstrap

if typ.TYPE_CHECKING:
    from khufu.domain.environment import Creation

_LIMIT = 16384
_CONTAINER = "{{.Id}} {{.Image}} {{.ImageDigest}}"
_IMAGE = "{{.Id}} {{.Digest}} {{.Os}}/{{.Architecture}} {{json .RepoDigests}}"
_ID = r"[0-9a-f]{64}"
_NODE = re.compile(rf"({_ID}) ({_ID}) (sha256:{_ID})\n")
# Podman limits the ASCII name before the digest. Registry labels may be
# mixed case, but path components and the frozen pin are case sensitive.
_LABEL = r"[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?"
_REGISTRY = rf"{_LABEL}(?:\.{_LABEL})*(?::[0-9]+)?"
_COMPONENT = r"[a-z0-9]+(?:(?:\.|__?|-+)[a-z0-9]+)*"
_REPOSITORY = re.compile(
    rf"(?=.{{1,255}}@)(?:{_REGISTRY}/)?{_COMPONENT}(?:/{_COMPONENT})*@sha256:{_ID}"
)


@dc.dataclass(frozen=True, slots=True)
class NodeFacts:
    """Podman observations only, with no inference about readiness."""

    container_id: str
    config_id: str
    reported_digest: str
    platform: str
    repository_pin: str


async def _read(uid: int, platform: str, kind: str, identifier: str) -> str:
    """Read one bounded projection in the verified local worker.

    Returns
    -------
    str
        Empty on inconsistent host or process evidence.
    """
    worker = current_worker()
    check_worker(worker)
    if uid != worker.account.uid or platform != worker.platform:
        return ""
    identities(uid, worker.search_path)
    template = _CONTAINER if kind == "container" else _IMAGE
    command = _podman(
        "--remote=false", kind, "inspect", "--format", template, identifier
    )
    out, err = ByteSink(_LIMIT), ByteSink(_LIMIT)
    context = cuprum.ExecutionContext(
        stdout_sink=out, stderr_sink=err, encoding="latin-1", cancel_grace=0
    )
    async with asyncio.timeout(5):
        result = await command.run(context=context, capture=False, echo=True)
    if any((result.exit_code, err.tell(), out.tell() > _LIMIT)):
        return ""
    return out.getvalue()


def _matches(facts: NodeFacts, line: str) -> bool:
    """Compare the exact config and independent repository membership.

    Returns
    -------
    bool
        True only for a single coherent projection.
    """
    prefix = f"{facts.config_id} {facts.reported_digest} {facts.platform} "
    if not line.startswith(prefix) or not re.fullmatch(r"[ -~]+\n", line):
        return False
    pins = json.loads(line[len(prefix) : -1])
    return (
        isinstance(pins, list)
        and all(isinstance(pin, str) and _REPOSITORY.fullmatch(pin) for pin in pins)
        and len(set(pins)) == len(pins)
        and facts.repository_pin in pins
    )


async def inspect_node(request: Creation, origin: bootstrap.Origin) -> NodeFacts:
    """Observe the exact container and the image it references.

    Returns
    -------
    NodeFacts
        For example, a pin appearing second still matches.

    Raises
    ------
    bootstrap.TargetMismatchError
        On absent, ambiguous or inconsistent evidence.
    """
    bootstrap.require_origin(origin)
    uid = origin.backend.uid
    container = origin.created_container
    try:
        platform = request.platform
        first = await _read(uid, platform, "container", container)
        match = _NODE.fullmatch(first)
        if match and match[1] == container:
            facts = NodeFacts(
                container, match[2], match[3], platform, request.repository_pin
            )
            second = await _read(uid, platform, "image", facts.config_id)
            if _matches(facts, second):
                return facts
    except OSError, ValueError, RecursionError:
        pass
    msg = "Cannot establish node identity"
    raise bootstrap.TargetMismatchError(msg)
