"""Follow a cursor through the generated parser."""

import io
import json

from pytest_bdd import given, scenario, then, when

from khufu.cli.protocol import invoke
from khufu.schemas.bounds import Page


@scenario("features/bounds.feature", "Read a second page through the generated client")
def test_resume() -> None:
    """Observe the end of a two-page result."""


@given("a stable list of two applications", target_fixture="apps")
def applications() -> Page:
    """Provide one immutable revision.

    Returns
    -------
    Page
        Ordered consumer names.
    """
    return Page(("episodic", "ghillie"), "apps-1")


@when("the client follows the first cursor", target_fixture="second")
def follow(apps: Page) -> str:
    """Inspect both streams on each request.

    Returns
    -------
    str
        The second document.
    """
    args = ["app", "list", "--limit", "1"]
    err = io.StringIO()
    out = io.StringIO()
    first = invoke(args, lambda _: apps, stdout=out, stderr=err)
    assert first == 0, "Listing failed"
    body = json.loads(out.getvalue())
    assert body["result"]["items"] == ["episodic"], "Missing first app"
    args.extend(("--cursor", body["next_cursor"]))
    final = io.StringIO()
    status = invoke(args, lambda _: apps, stdout=final, stderr=err)
    assert status == 0, "Continuation failed"
    assert not err.getvalue(), "Unexpected diagnostic"
    return final.getvalue()


@then("the second page contains only the remaining application")
def check_final(second: str) -> None:
    """Require the final record and a terminal cursor."""
    body = json.loads(second)
    assert body["result"]["items"] == ["ghillie"], "Incorrect remaining app"
    assert body["next_cursor"] is None, "Trailing cursor"
