"""Follow real agent-context cursors across commands and public IDs."""

import functools
import io
import json

import pytest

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
