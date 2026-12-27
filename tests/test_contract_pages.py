"""Reassemble expanded agent context over generated validated inventories.

The shared selector must bound encoded pages, preserve the profile group and
bind cursors to public contract changes. Use app get as the independent query
for each row and the installed tests for filesystem discovery.
"""

import dataclasses as dc
import json
from pathlib import Path

import hypothesis as hy
import pytest
from hypothesis import strategies as st

from khufu import console
from khufu.cli import agent_context, discovery, registry
from khufu.domain.contract import Cache, Contract
from khufu.schemas.bounds import Page, select_page
from khufu.schemas.contract import decode
from khufu.schemas.envelope import Failure, Success, encode

_REQUEST = "req_" + "0" * 16


def _inventory(flags: list[tuple[bool, bool, bool, bool]]) -> agent_context.Inventory:
    """Vary service bindings, fixture presence and persistence independently.

    Returns
    -------
    Inventory
        Ordered applications and a real profile named like the first application.
    """
    base = decode(
        (Path(__file__).parent / "fixtures/contracts/ghillie.toml").read_bytes()
    )
    contracts = tuple(
        dc.replace(
            base,
            application=f"app-{index}",
            postgres=base.postgres if postgres else None,
            environment=base.environment if postgres else (),
            cache=Cache("redis", "single-primary") if cache else None,
            storage=dc.replace(base.storage, persistence_required=persistent),
            checks=dc.replace(base.checks, fixtures=("load",) if fixture else ()),
        )
        for index, (postgres, cache, persistent, fixture) in enumerate(flags)
    )
    return agent_context.Inventory(
        tuple(c.application for c in contracts), ("app-0",), contracts
    )


def _records(page: Page, limit: int) -> list[object]:
    """Recover every detail, checking the complete wire bytes on each page.

    Returns
    -------
    list[object]
        Public contracts in wire order.
    """
    values: dict[str, object] = {"limit": limit}
    rows = []
    profiles = []
    for _ in range(64):
        result = select_page(page, "agent-context", values, _REQUEST)
        assert isinstance(result, Success), "Unexpected page failure"
        text = encode(result, command="agent-context", request_id=_REQUEST) + "\n"
        assert len(text.encode()) <= 65536, "Page byte budget exceeded"
        data = json.loads(text)["result"]
        profiles.extend(data["profiles"])
        rows.extend(data["application_contracts"])
        if not result.truncated:
            break
        assert result.next_cursor, "Missing continuation"
        values["cursor"] = result.next_cursor
    else:
        pytest.fail("Page sequence failed to terminate")
    assert profiles == ["app-0"], "Profile contamination"
    return rows


def _expected(contract: Contract) -> object:
    """Read one application through the app get projection.

    Returns
    -------
    object
        The public contract after JSON encoding.
    """
    result = discovery.detail((contract,))
    assert isinstance(result, Success), "Known id refused"
    return json.loads(encode(result, command="app.get", request_id=_REQUEST))["result"]


@hy.given(
    st.lists(st.tuples(*(st.booleans() for _ in range(4))), min_size=1, max_size=8),
    st.integers(1, 200),
)
@hy.example([(True, False, True, False)], 1)
@hy.example([(False, True, False, True)], 200)
@hy.settings(max_examples=30, deadline=None)
def test_detail_pages(flags: list[tuple[bool, bool, bool, bool]], limit: int) -> None:
    """All valid limits preserve group membership and bind contract changes."""
    inventory = _inventory(flags)
    query = registry.parse_request(registry.build_app(), ["agent-context", "--detail"])
    page = console._context(query, inventory)
    assert isinstance(page, Page), "Invalid inventory"
    assert _records(page, limit) == list(map(_expected, inventory.contracts)), (
        "Wrong details"
    )
    first = select_page(page, "agent-context", {"limit": 1}, _REQUEST)
    assert isinstance(first, Success), "Invalid first page"
    assert first.next_cursor, "Missing stale witness"
    a, b, c, d = flags[0]
    changed = console._context(query, _inventory([(a, b, not c, d), *flags[1:]]))
    assert isinstance(changed, Page), "Invalid changed inventory"
    stale = select_page(
        changed, "agent-context", {"limit": 1, "cursor": first.next_cursor}, _REQUEST
    )
    assert isinstance(stale, Failure), "Stale page succeeded"
    assert stale.code == "STALE_PAGE", "Stale cursor accepted"
