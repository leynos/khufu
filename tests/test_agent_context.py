"""Check the read-only projection against independent workflow expectations."""

import json
import shlex
import typing as typ

import pytest
from cyclopts import CycloptsError
from hypothesis import given as generate
from hypothesis import strategies as st
from pytest_bdd import given, scenarios, then, when

from khufu.cli.agent_context import Inventory, agent_context
from khufu.cli.descriptors import COMMANDS
from khufu.cli.registry import build_app, parse_request
from khufu.skills.workflow import skill_path

if typ.TYPE_CHECKING:
    from syrupy.assertion import SnapshotAssertion

APP = build_app()
EMPTY = Inventory()


def _read(*flags: str, inventory: Inventory = EMPTY) -> dict[str, object]:
    """Pass selectors through the real parser.

    Returns
    -------
    dict[str, object]
        Decoded JSON payload.
    """
    request = parse_request(APP, ["agent-context", *flags])
    return json.loads(json.dumps(agent_context(request, inventory)))


def test_index() -> None:
    """Expose the full command inventory without expanded examples."""
    index = _read()
    expected = [{"name": " ".join(c.path), "effect": c.effect.value} for c in COMMANDS]
    assert index["commands"] == expected, "Index diverged from registry"
    assert index["applications"] == [], "Unconfigured applications advertised"
    assert index["profiles"] == [], "Unconfigured profiles advertised"
    assert index["schema_versions"] == {"agent-context": "1.0"}, "Missing version"


@pytest.mark.parametrize("flags", [[], ["--detail"]])
def test_default_payload_size(flags: list[str]) -> None:
    """Both production projections must leave room for their envelope."""
    encoded = json.dumps(_read(*flags)).encode()
    assert len(encoded) < 64000, "Index no longer fits the response budget"


def test_expanded_plan(snapshot: SnapshotAssertion) -> None:
    """Pin the projection and independently verify meaningful parameters."""
    result = _read("--command", "plan create")
    assert result == snapshot, "Unexpected public shape"
    assert (
        "smoke" in json.loads(json.dumps(result))["commands"][0]["enums"]["--suite"]
    ), "Lost smoke"


def test_details() -> None:
    """Include explicit effects and parse every expanded example."""
    expanded = json.loads(json.dumps(_read("--detail")))["commands"]
    assert len(expanded) == len(COMMANDS), "Missing command"
    records = {record["name"]: record for record in expanded}
    for item in COMMANDS:
        record = records[" ".join(item.path)]
        assert record["examples"], "Missing examples"
        for tokens in record["examples"]:
            parsed = parse_request(APP, tokens)
            assert parsed.command is item, "Example bound to another command"
    assert records["environment delete"]["cluster_write"], "Cluster effect omitted"
    assert records["jobs prune"]["destructive"], "Destructive effect omitted"
    assert not records["jobs prune"]["cluster_write"], "Prune cannot delete clusters"
    assert records["profile update"]["local_write"], "Local effect missing"
    assert records["doctor"]["execution"], "Host probes missing"
    assert records["run create"]["network"], "Network requirement missing"
    assert records["run create"]["idempotency"], "Key scope missing"
    assert not records["skill-path"]["network"], "Unexpected network dependency"


@generate(st.lists(st.sampled_from(["episodic", "ghillie"]), max_size=10))
def test_public_inventory(ids: list[str]) -> None:
    """Duplicate input and ordering do not affect public IDs."""
    inventory = Inventory(tuple(ids), ("local", "local"))
    result = _read(inventory=inventory)
    assert result["applications"] == sorted(set(ids)), "Unstable inventory"
    assert result["profiles"] == ["local"], "Duplicate profile"


@pytest.mark.parametrize("detail", [(), ("--detail",)])
@pytest.mark.parametrize("command", [(), ("--command", "plan create")])
def test_application_selection(
    detail: tuple[str, ...], command: tuple[str, ...]
) -> None:
    """Only matching application IDs appear in the public inventory."""
    inventory = Inventory(("episodic", "ghillie"))
    result = _read("--application", "ghillie", *command, *detail, inventory=inventory)
    assert result["applications"] == ["ghillie"], "Application filter ignored"


@pytest.mark.parametrize("selector", ["--command", "--application"])
@pytest.mark.parametrize("detail", [(), ("--detail",)])
@pytest.mark.parametrize(
    "value",
    ["missing", "界" * 22000, "bad\x1b[31m"],
    ids=["unknown", "large", "control"],
)
def test_invalid_selection(selector: str, detail: tuple[str, ...], value: str) -> None:
    """Never interpolate an invalid selector into diagnostics."""
    with pytest.raises(ValueError, match=r"^Unknown (command|application) selection$"):
        _read(selector, value, *detail)


def _invocation(line: str) -> list[str]:
    """Parse a single invocation with the production registry.

    Returns
    -------
    list[str]
        Bound tokens without the executable.

    Raises
    ------
    ValueError
        A shell fence includes another executable.
    """
    tokens = shlex.split(line)
    if tokens[:1] != ["khufu"]:
        msg = "Expected Khufu invocation"
        raise ValueError(msg)
    parse_request(APP, tokens[1:])
    return tokens[1:]


def _toggle_fence(line: str, *, inside: bool) -> bool:
    """Match both ends of a shell block exactly.

    Returns
    -------
    bool
        Whether a command line must follow.

    Raises
    ------
    ValueError
        A fence is missing its expected language or delimiter.
    """
    expected = "```" if inside else "```sh"
    if line != expected:
        msg = "Malformed fence"
        raise ValueError(msg)
    return not inside


def _check_prose(line: str) -> None:
    """Reject commands outside executable example blocks.

    Raises
    ------
    ValueError
        A workflow step would bypass validation.
    """
    if line.lstrip().startswith("khufu "):
        msg = "Unfenced invocation"
        raise ValueError(msg)


def _examples(text: str) -> list[list[str]]:
    """Require one command per line in each shell fence.

    Returns
    -------
    list[list[str]]
        Checked command tokens without the executable name.

    Raises
    ------
    ValueError
        A fence or invocation is malformed or absent.
    """
    inside = False
    examples = []
    for line in text.splitlines():
        if line.startswith("```"):
            inside = _toggle_fence(line, inside=inside)
        elif inside:
            examples.append(_invocation(line))
        else:
            _check_prose(line)
    if inside or not examples:
        msg = "Missing workflow examples or closing fence"
        raise ValueError(msg)
    return examples


@pytest.mark.parametrize(
    "text", ["", "```sh", "```bash", "```sh\ninvalid", "khufu bad"]
)
def test_invalid_skill(text: str) -> None:
    """Do not pass on missing or malformed workflows."""
    with pytest.raises(ValueError, match=r"Malformed|Missing|Expected|Unfenced"):
        _examples(text)


def test_unknown_skill_option() -> None:
    """The parser must reject a typo in a real example."""
    invalid = (
        skill_path()
        .read_text(encoding="utf-8")
        .replace("--suite smoke", "--suite smoke --unknown-suite", 1)
    )
    with pytest.raises(CycloptsError):
        _examples(invalid)


scenarios("features/agent_context.feature")


@given("the packaged instructions", target_fixture="instructions")
def packaged_instructions() -> str:
    """Read the actual workflow.

    Returns
    -------
    str
        Packaged Markdown.
    """
    return skill_path().read_text(encoding="utf-8")


@when("every example is parsed", target_fixture="plans")
def parse_workflows(instructions: str) -> list[dict[str, str | bool | int]]:
    """Extract plan bindings only after validating all examples.

    Returns
    -------
    list[dict[str, str | bool | int]]
        Bound plan arguments.
    """
    requests = [parse_request(APP, args) for args in _examples(instructions)]
    return [r.values for r in requests if r.command.path == ("plan", "create")]


@then("both consumer smoke plans bind")
def check_consumers(plans: list[dict[str, str | bool | int]]) -> None:
    """Require the actual application, suite and format for both plans."""
    expected = [
        {"app": app, "suite": "smoke", "json": True} for app in ("episodic", "ghillie")
    ]
    assert plans == expected, "Unexpected workflow arguments"
