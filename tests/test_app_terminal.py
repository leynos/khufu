"""Exercise application listing through a real Linux pseudo-terminal."""

import contextlib
import io
import json
import os
import select
import typing as typ

import pytest

from khufu.adapters.contract import Checkout
from khufu.application.contract import discover
from khufu.cli.discovery import listing
from khufu.cli.protocol import invoke
from tests.discovery_state import expected_contract
from tests.test_contract_discovery import _checkout

if typ.TYPE_CHECKING:
    from pathlib import Path

    from khufu.schemas.bounds import Page


@pytest.fixture
def inventory(tmp_path: Path) -> Page:
    """Load both consumer contracts for one-record page checks.

    Returns
    -------
    Page
        Ordered public rows from the fixture checkouts.
    """
    return listing(
        tuple(
            discover(Checkout(_checkout(tmp_path / name, name)))
            for name in ("episodic", "ghillie")
        )
    )


def _run(page: Page, destination: typ.TextIO, *args: str) -> None:
    """Require successful protocol output on stdout alone."""
    errors = io.StringIO()
    status = invoke(
        ("app", "list", "--limit", "1", *args),
        lambda _: page,
        stdout=destination,
        stderr=errors,
    )
    assert status == 0, errors.getvalue()
    assert not errors.getvalue(), "Unexpected diagnostic"


def _terminal(page: Page, *args: str) -> str:
    """Capture a bounded response before closing the terminal slave.

    Returns
    -------
    str
        Terminal output with line endings normalized.
    """
    master, slave = os.openpty()
    with contextlib.ExitStack() as stack:
        stack.callback(os.close, master)
        output = stack.enter_context(os.fdopen(slave, "w", encoding="utf-8"))
        assert output.isatty(), "Missing terminal"
        _run(page, output, *args)
        output.flush()
        chunks = []
        while select.select([master], [], [], 0.1)[0]:
            chunks.append(os.read(master, 4096))
        return b"".join(chunks).decode().replace("\r\n", "\n")


def test_visible_pages(inventory: Page) -> None:
    """Replay the printed cursor without leaking a sibling onto either page."""
    first = _terminal(inventory)
    rows, separator, cursor = first.partition("--cursor ")
    assert rows == "episodic\n", "Expected only the first selected application"
    assert separator, "Missing cursor argument"
    assert cursor.strip(), "Missing replay control"
    final = _terminal(inventory, "--cursor", cursor.strip())
    assert final == "ghillie\n", "Incorrect final page or extra continuation"


def test_empty_listing() -> None:
    """An empty inventory should be distinguishable from generic success."""
    assert _terminal(listing(())) == "No applications found.\n", "Missing empty result"


def test_machine_listing(inventory: Page) -> None:
    """Explicit JSON and redirected output retain the same public envelope."""
    wire = _terminal(inventory, "--json")
    redirected = io.StringIO()
    _run(inventory, redirected)
    left, right = (json.loads(value) for value in (wire, redirected.getvalue()))
    assert left.pop("request_id"), "Missing explicit identity"
    assert right.pop("request_id"), "Missing identity"
    assert left == right, "Machine modes disagree"
    assert left["truncated"], "Missing truncation"
    assert left["next_cursor"], "Missing machine cursor"
    contract = expected_contract("episodic")
    fields = ("application", "schema_version", "postgres", "cache")
    summary = {field: contract[field] for field in fields}
    assert left["result"]["items"] == [summary], "Changed public fields"
