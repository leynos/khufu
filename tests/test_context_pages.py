"""Reconstruct ordered command and inventory pages through khufu.console.

Vary khufu.cli.agent_context.Inventory and follow khufu.schemas.bounds cursors
to detect missing records, revision mismatches and byte accounting errors in
both compact and expanded responses.
"""

import functools
import io
import json

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from khufu import console
from khufu.cli import descriptors
from khufu.cli.agent_context import Inventory
from khufu.cli.descriptors import COMMANDS


def _read(inventory: Inventory, flags: list[str], expected: int = 0) -> str:
    """Parse and render a page using the actual operation.

    Returns
    -------
    str
        Its complete machine document.
    """
    operation = functools.partial(console._context, inventory=inventory)
    out, err = io.StringIO(), io.StringIO()
    status = console.invoke(
        ["agent-context", *flags], operation, stdout=out, stderr=err
    )
    assert status == expected, "Unexpected context page status"
    document = err.getvalue() if expected else out.getvalue()
    assert len(document.encode()) <= 65536, "Oversized context page"
    return document


@pytest.mark.parametrize("detail", [[], ["--detail"]])
def test_context_continuation(detail: list[str]) -> None:
    """Collect every record even when both inventories independently overflow."""
    names = tuple(f"{i:04d}-" + "界" * 250 for i in range(70))
    inventory = Inventory(names, names)
    commands, profiles, applications = [], [], []
    flags = [*detail, "--limit", "60"]
    cursor = []
    for _ in range(12):
        document = json.loads(_read(inventory, [*flags, *cursor]))
        result = document["result"]
        commands.extend(item["name"] for item in result["commands"])
        profiles.extend(result["profiles"])
        applications.extend(result["applications"])
        if not document["truncated"]:
            break
        cursor = ["--cursor", document["next_cursor"]]
    else:
        pytest.fail("Continuation did not terminate")
    assert cursor, "Never exercised pagination"
    assert commands == [" ".join(c.path) for c in COMMANDS], "Command gap"
    assert profiles == list(names), "Profile gap"
    assert applications == list(names), "Application gap"


def test_context_revision() -> None:
    """Reject replay after the public profile list changes."""
    first = json.loads(_read(Inventory(), []))
    assert len(first["result"]["commands"]) == 20, "Default page ignored"
    flags = ["--cursor", first["next_cursor"]]
    second = json.loads(_read(Inventory(), flags))
    assert not second["truncated"], "Unexpected final continuation"
    changed = Inventory(profiles=("local",))
    problem = json.loads(_read(changed, flags, 5))
    assert problem["error"]["code"] == "STALE_PAGE", "Stale profile list accepted"


def test_independent_local_write() -> None:
    """A potential cluster operation need not write local state."""
    cluster = descriptors.Effect.CLUSTER
    remote = descriptors._command("remote", cluster)
    both = descriptors._command("both", cluster, descriptors._Inputs(local_write=True))
    assert not remote.local_write, "Highest effect implied a local write"
    assert both.local_write, "Explicit local write omitted"


def _last(value: str, flags: list[str], expected: int = 0) -> str:
    """Follow a command page to its sole remaining profile.

    Returns
    -------
    str
        Exact response bytes decoded as UTF-8.
    """
    inventory = Inventory(profiles=(value,))
    args = [*flags, "--limit", str(len(COMMANDS))]
    first = json.loads(_read(inventory, args))
    assert first["truncated"], "Missing final profile"
    return _read(inventory, [*args, "--cursor", first["next_cursor"]], expected)


@pytest.mark.parametrize("detail", [[], ["--detail"]])
@pytest.mark.parametrize("target", [65535, 65536, 65537])
def test_final_profile(detail: list[str], target: int) -> None:
    """Charge the emitted Unicode string exactly, excluding its internal tag."""
    prefix = "界🚀"
    size = len(_last(prefix, detail).encode())
    value = prefix + "x" * (target - size)
    if target > 65536:
        problem = json.loads(_last(value, detail, 70))
        assert problem["error"]["code"] == "RESPONSE_TOO_LARGE", "Overflow accepted"
    else:
        document = _last(value, detail)
        assert len(document.encode()) == target, "Wrong wire size"
        assert json.loads(document)["result"]["profiles"] == [value], "Lossy profile"


@pytest.mark.parametrize("detail", [[], ["--detail"]])
def test_array_separators(detail: list[str]) -> None:
    """The first entry of each array needs no comma."""
    args = [*detail, "--limit", "200"]
    prefix = ("界🚀",)
    sample = _read(Inventory(prefix, prefix), args)
    value = prefix[0] + "x" * (65536 - len(sample.encode()))
    document = _read(Inventory(prefix, (value,)), args)
    assert len(document.encode()) == 65536, "Charged a phantom separator"
    assert not json.loads(document)["truncated"], "Unexpected continuation"


_NAMES = st.lists(st.text(alphabet="a界🚀", min_size=1, max_size=48), max_size=15)
_STORES = st.builds(Inventory, _NAMES.map(tuple), _NAMES.map(tuple))


@settings(max_examples=15, deadline=5000)
@given(inventory=_STORES, limit=st.integers(10, 200), detailed=st.booleans())
def test_reconstruct(inventory: Inventory, limit: int, *, detailed: bool) -> None:
    """A bounded cursor walk recovers every distinct public item in order."""
    flags = ["--limit", str(limit)]
    if detailed:
        flags.append("--detail")
    expected = {
        "commands": [" ".join(c.path) for c in COMMANDS],
        "applications": sorted(set(inventory.applications)),
        "profiles": sorted(set(inventory.profiles)),
    }
    collected = {key: [] for key in expected}
    cursor = []
    for _ in range(7):
        page = json.loads(_read(inventory, [*flags, *cursor]))
        result = page["result"]
        collected["commands"].extend(c["name"] for c in result["commands"])
        for key in ("applications", "profiles"):
            collected[key].extend(result[key])
        if not page["truncated"]:
            break
        cursor = ["--cursor", page["next_cursor"]]
    else:
        pytest.fail("Exceeded page count for 63 small records")
    assert collected == expected, "Records lost or repeated"


@settings(max_examples=15, deadline=5000)
@given(before=_STORES, after=_STORES, profile=st.booleans())
def test_changed_inventory(
    before: Inventory, after: Inventory, *, profile: bool
) -> None:
    """Make at least one collection differ, even on identical generated pairs."""
    changed = Inventory(
        after.applications if profile else (*after.applications, "extra"),
        (*after.profiles, "extra") if profile else after.profiles,
    )
    first = json.loads(_read(before, []))
    error = json.loads(_read(changed, ["--cursor", first["next_cursor"]], 5))
    assert error["error"]["code"] == "STALE_PAGE", "Stale cursor accepted"
