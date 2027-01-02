"""Exercise the published report declaration through schema and planning."""

import re
import typing as typ
from pathlib import Path

import pytest
from pytest_bdd import given, scenario, then, when

from khufu.application.checks import PlannedChecks, plan_checks
from khufu.schemas.contract import ContractError, decode

if typ.TYPE_CHECKING:
    import collections.abc as cabc

LANGUAGES = {
    "install-from-release-lock": "sh",
    "corbusier-contract": "toml",
    "decode-contract": "python",
    "ghillie-report": "toml",
    "validation-workflow": "bash",
    "machine-success": "json",
    "environment-deletion": "bash",
    "local-workflow": "bash",
}


def _body(lines: cabc.Iterator[str]) -> bytes:
    """Consume the lines of an open block through its closing fence.

    Returns
    -------
    bytes
        For example, the declaration in the ghillie-report block.

    Raises
    ------
    AssertionError
        When the closing fence is missing.
    """
    body: list[str] = []
    for content in lines:
        if content == "```":
            assert any(part.strip() for part in body), "Empty example"
            return ("\n".join(body) + "\n").encode()
        nested = content.startswith(("<!-- tested-example:", "```"))
        assert not nested, "Nested fence"
        body.append(content)
    msg = "Unterminated example"
    raise AssertionError(msg)


def examples(document: str) -> dict[str, bytes]:
    """Collect adjacent named blocks in the guide's triple-backtick format.

    Returns
    -------
    dict[str, bytes]
        For example, the Ghillie declaration under ghillie-report.
    """
    blocks: dict[str, bytes] = {}
    lines = iter(document.splitlines())
    for line in lines:
        assert not line.lstrip().startswith("```"), "Unmarked example"
        if not line.startswith("<!-- tested-example:"):
            continue
        marker = re.fullmatch(r"<!-- tested-example: ([a-z0-9-]+) -->", line)
        assert marker, "Invalid marker"
        name = marker[1]
        assert name not in blocks, "Duplicate example"
        assert name in LANGUAGES, "Unexpected example"
        assert next(lines, "") == "```" + LANGUAGES[name], "Wrong opening fence"
        blocks[name] = _body(lines)
    assert blocks.keys() == LANGUAGES.keys(), "Missing example"
    return blocks


def report_contract() -> bytes:
    """Return a Ghillie contract with the guide's checks for decode().

    Returns
    -------
    bytes
        The complete application contract.
    """
    tests = Path(__file__).parent
    guide = (tests.parent / "docs/users-guide.md").read_text(encoding="utf-8")
    fixture = (tests / "fixtures/contracts/ghillie.toml").read_bytes()
    prefix, boundary, _ = fixture.partition(b"[checks]")
    assert boundary, "Missing fixture boundary"
    return prefix + examples(guide)["ghillie-report"]


MARK = "<!-- tested-example: ghillie-report -->\n"
BLOCK = MARK + "```toml\n[checks]\n```\n"


@pytest.mark.parametrize(
    ("text", "reason"),
    [
        ("", "Missing example"),
        (BLOCK + BLOCK, "Duplicate example"),
        (BLOCK.removeprefix(MARK), "Unmarked example"),
        (BLOCK.removesuffix("```\n"), "Unterminated example"),
        (BLOCK.replace("toml", "sh"), "Wrong opening fence"),
        (MARK + "\n" + BLOCK, "Wrong opening fence"),
        (BLOCK.replace("[checks]", ""), "Empty example"),
        (BLOCK.replace("[checks]", MARK), "Nested fence"),
        (MARK.replace("ghillie-report", ""), "Invalid marker"),
        (MARK.replace("ghillie-report", "unknown"), "Unexpected example"),
    ],
)
def test_invalid_example(text: str, reason: str) -> None:
    """Require the specific structural refusal before checking completeness."""
    with pytest.raises(AssertionError, match=reason):
        examples(text)


def test_invalid_report() -> None:
    """A missing service binding must still fail schema validation."""
    raw = report_contract().replace(b'["GHILLIE_DATABASE_URL"]', b'["UNKNOWN"]')
    with pytest.raises(ContractError) as error:
        decode(raw)
    expected = "/checks/declarations/deterministic-report/secret_refs/0"
    assert error.value.failure.field == expected, "Wrong field"


@scenario("features/checks.feature", "Plan the documented report")
def test_documented_report() -> None:
    """Use the published checks table in the real planner."""


given("the published Ghillie declaration", target_fixture="declaration")(
    report_contract
)


@when("planning the documented checks", target_fixture="planned")
def plan_report(declaration: bytes) -> PlannedChecks:
    """Require a plan without host approval.

    Returns
    -------
    PlannedChecks
        The ordered report job.
    """
    planned = plan_checks(decode(declaration), "a" * 40)
    assert isinstance(planned, PlannedChecks), "Report refused"
    return planned


@then("one required report job uses the database binding")
def verify_report(planned: PlannedChecks) -> None:
    """Check the application operation and its credential reference."""
    (report,) = planned.ordered
    assert report.identifier == "deterministic-report", "Wrong check"
    assert report.required, "Optional report"
    assert report.executor == "job", "Wrong executor"
    assert report.secret_refs == ("GHILLIE_DATABASE_URL",), "Wrong binding"
    assert not planned.approvals, "Unexpected host approval"
