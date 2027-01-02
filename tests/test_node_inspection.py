"""Check inspection decisions against controlled Podman replies.

These unit tests use the injected host seam. The public function and a mocked
executable are covered by test_node_inspection_bdd.
"""

import asyncio
import dataclasses as dc
import json
import typing as typ

import pytest
from hypothesis import given
from hypothesis import strategies as st

from khufu.domain.bootstrap import TargetMismatchError
from tests.node_fixture import (
    ALIAS,
    BACKEND,
    CONFIG,
    CONTAINER,
    CONTAINER_QUERY,
    DIGEST,
    FIRST,
    IMAGE,
    IMAGE_QUERY,
    ORIGIN,
    PIN,
    SECOND,
    FakePodman,
    inspect,
    reject_image,
)

if typ.TYPE_CHECKING:
    from khufu.domain import bootstrap


@given(st.text(max_size=70))
def test_invalid_identifier(value: str) -> None:
    """Invalid caller input cannot reach command construction."""
    podman = FakePodman()
    with pytest.raises(TargetMismatchError):
        inspect(podman, origin=dc.replace(ORIGIN, created_container="!" + value))
    assert not podman.commands, "Built a command for an invalid identifier"


@pytest.mark.parametrize(
    "origin",
    [
        dc.replace(ORIGIN, created_container=value)
        for value in (
            CONTAINER[:-1],
            CONTAINER + "a",
            CONTAINER.upper(),
            "preview",
            "--help",
        )
    ]
    + [
        dc.replace(ORIGIN, absent=False),
        dc.replace(ORIGIN, backend=dc.replace(BACKEND, uid=1001)),
        dc.replace(ORIGIN, backend=dc.replace(BACKEND, local_rootless=False)),
    ],
)
def test_origin(origin: bootstrap.Origin) -> None:
    """Even a clean worker must reject unbound or partial origin evidence."""
    podman = FakePodman()
    with pytest.raises(TargetMismatchError):
        inspect(podman, origin=origin)
    assert not podman.commands, "Queried an unattributed container"


@pytest.mark.parametrize(
    "first",
    [
        "",
        FIRST[:-1],
        FIRST + FIRST,
        FIRST.replace(CONFIG, CONFIG[:12]),
        FIRST.replace(DIGEST, "sha256:abc"),
        FIRST.replace(CONTAINER, CONFIG),
    ],
)
def test_stop(first: str) -> None:
    """Refuse before using an uncertain config identifier."""
    podman = FakePodman(first)
    with pytest.raises(TargetMismatchError) as refusal:
        inspect(podman)
    assert refusal.value.__cause__ is not None, "Lost the refusal cause"
    assert podman.commands == [CONTAINER_QUERY], "Used an uncertain config"


@pytest.mark.parametrize(
    "second",
    [
        IMAGE.replace(CONFIG, CONTAINER),
        IMAGE.replace(DIGEST, "sha256:" + "d" * 64, 1),
        IMAGE.replace("amd64", "arm64"),
        IMAGE + IMAGE,
        IMAGE[:-1],
        "",
        IMAGE.replace("kindest", "alien"),
        SECOND + "null\n",
        SECOND + "[\n",
        *[
            SECOND + json.dumps(data) + "\n"
            for data in (
                [],
                PIN,
                {PIN: 1},
                [PIN, False],
                [PIN, PIN],
                ["bad", PIN],
            )
        ],
    ],
)
def test_image(second: str) -> None:
    """Require independent identity, digest, platform and pin checks."""
    reject_image(second)


@pytest.mark.parametrize("name", ["episodic", "ghillie"])
@pytest.mark.parametrize("removed", [False, True])
def test_repeat(name: str, *, removed: bool) -> None:
    """Read fresh evidence, accepting reordered aliases until replacement."""
    reordered = SECOND + json.dumps([PIN, ALIAS]) + "\n"
    last = OSError() if removed else FIRST.replace(CONTAINER, CONFIG)
    podman = FakePodman(FIRST, IMAGE, FIRST, reordered, last)
    first = inspect(podman, name=name)
    assert inspect(podman, name=name) == first, "Order influenced comparison"
    with pytest.raises(TargetMismatchError):
        inspect(podman, name=name)
    expected = [CONTAINER_QUERY, IMAGE_QUERY] * 2 + [CONTAINER_QUERY]
    assert podman.commands == expected, "Stale or extra command"


@pytest.mark.parametrize(
    ("error", "reason"), [(TimeoutError(), "timeout"), (OSError("lost"), "lost")]
)
def test_command_failure(error: OSError, reason: str) -> None:
    """Convert a command failure to a refusal that keeps its cause."""
    podman = FakePodman(error)
    with pytest.raises(TargetMismatchError) as refusal:
        inspect(podman)
    assert str(refusal.value.__cause__) == reason, "Wrong refusal category"
    assert podman.commands == [CONTAINER_QUERY], "Continued after a failure"


def test_cancellation() -> None:
    """Cancellation must reach the caller without becoming a refusal."""
    podman = FakePodman(asyncio.CancelledError())
    with pytest.raises(asyncio.CancelledError):
        inspect(podman)
    assert podman.commands == [CONTAINER_QUERY], "Retried a cancelled read"


@pytest.mark.parametrize("size", [16384, 16385, 100000])
def test_capture(size: int) -> None:
    """Distinguish permitted JSON whitespace from an otherwise valid overflow."""
    podman = FakePodman(FIRST, IMAGE[:-1].ljust(size - 1) + "\n")
    if size == 16384:
        assert inspect(podman).repository_pin == PIN, "Rejected exact limit"
        return
    with pytest.raises(TargetMismatchError) as refusal:
        inspect(podman)
    assert str(refusal.value.__cause__) == "overflow", "Wrong refusal category"


@pytest.mark.parametrize("first", [True, False])
@pytest.mark.parametrize(
    "name",
    [
        "Registry.example.com:5000/team/a__b---c.d",
        "team/a_b",
        "node",
        "a" * 255,
    ],
)
def test_repository_alias(name: str, *, first: bool) -> None:
    """An unrelated valid alias never selects or replaces the required pin."""
    alias = f"{name}@{DIGEST}"
    pins = [alias, PIN, ALIAS] if first else [PIN, alias]
    image = SECOND + json.dumps(pins) + "\n"
    found = inspect(FakePodman(FIRST, image)).repository_pin
    assert found == PIN, "Alias changed the verified pin"
    missing = image.replace(PIN, PIN.replace("docker.io", "Docker.io"))
    reject_image(missing)


@pytest.mark.parametrize("first", [True, False])
@pytest.mark.parametrize(
    "name",
    [
        "registry.example/team/a..b",
        "registry.example/team/a___b",
        "registry.example/team/a-_b",
        "registry.example/team/Upper",
        "registry..example/team/node",
        "-registry.example/team/node",
        "registry.example:\u0661/team/node",
        "a" * 256,
    ],
)
def test_malformed_alias(name: str, *, first: bool) -> None:
    """A malformed alias invalidates even a response containing the exact pin."""
    alias = f"{name}@{DIGEST}"
    pins = [alias, PIN] if first else [PIN, alias]
    image = SECOND + json.dumps(pins) + "\n"
    reject_image(image)
