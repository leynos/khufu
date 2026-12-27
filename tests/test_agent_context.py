"""Check the read-only projection against independent workflow expectations."""

import io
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
from khufu.cli.protocol import invoke
from khufu.cli.registry import build_app, parse_request
from khufu.schemas.envelope import Exit, Failure, Success, encode
from khufu.skills.workflow import skill_path

if typ.TYPE_CHECKING:
    from syrupy.assertion import SnapshotAssertion

    from khufu.cli.registry import Request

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
    command = json.loads(json.dumps(result))["commands"][0]
    schema = command["request_schema"]
    assert schema["required"] == ["app", "suite"], "Lost mandatory fields"
    assert schema["properties"]["dry_run"] == {
        "type": "boolean",
        "x-cli-flag": "--dry-run",
    }, "Dry run lost"
    assert schema["properties"]["suite"]["enum"] == [
        "contract",
        "smoke",
        "integration",
    ], "Suite drift"
    assert schema["additionalProperties"] is False, "Unknown parameters accepted"
    assert command == snapshot, "Unexpected public shape"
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
    assert {key for key, entry in records.items() if entry["cluster_write"]} == {
        "environment create",
        "environment update",
        "environment delete",
        "run create",
        "jobs resume",
        "jobs cancel",
    }, "Incorrect cluster effects"
    assert records["report get"]["local_write"], "File delivery omitted"
    assert records["jobs cancel"]["cluster_write"], "Owned job termination omitted"
    assert records["jobs cancel"]["network"], "Cluster reconciliation omitted"
    assert records["jobs cancel"]["execution"], "Process cancellation omitted"
    assert not records["jobs cancel"]["submits"], "Cancellation submitted a new job"
    assert not records["endpoint create"]["cluster_write"], (
        "Forwarding changes no cluster resources"
    )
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


@pytest.mark.parametrize("detail", [(), ("--detail",)])
@pytest.mark.parametrize(
    "value",
    ["", "unknown", "\x1bhostile", "界" * 22000],
    ids=["empty", "absent", "control", "oversized"],
)
def test_known_application_bad_command(detail: tuple[str, ...], value: str) -> None:
    """Reach command validation after an application has resolved."""
    with pytest.raises(ValueError, match=r"^Unknown command selection$"):
        _read(
            "--application",
            "ghillie",
            "--command",
            value,
            *detail,
            inventory=Inventory(("ghillie",)),
        )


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


@pytest.mark.parametrize("detail", [(), ("--detail",)])
@pytest.mark.parametrize("target", [65535, 65536, 65537])
def test_unicode_wire(detail: tuple[str, ...], target: int) -> None:
    """Measure escaped Unicode in a complete machine envelope including newline."""
    args = ["agent-context", *detail]
    out, err = io.StringIO(), io.StringIO()
    value = "界🚀"

    def respond(request: Request) -> Success:
        """Supply application IDs to the real renderer.

        Returns
        -------
        Success
            The public projection.
        """
        return Success(agent_context(request, Inventory((value,))))

    assert invoke(args, respond, stdout=out, stderr=err) == 0, "Probe failed"
    value += "x" * (target - len(out.getvalue().encode()))
    out = io.StringIO()
    status = invoke(args, respond, stdout=out, stderr=err)
    if target <= 65536:
        assert status == 0, "Valid size refused"
        assert not err.getvalue(), "Unexpected error"
        assert len(out.getvalue().encode()) == target, "Byte limit drift"
        assert json.loads(out.getvalue())["result"]["applications"] == [value], (
            "Lossy output"
        )
    else:
        assert status == 70, "Overflow accepted"
        assert not out.getvalue(), "Partial success"
        assert len(err.getvalue().encode()) <= 65536, "Unbounded error"
        assert json.loads(err.getvalue())["error"]["code"] == "RESPONSE_TOO_LARGE", (
            "Wrong failure"
        )


def test_wire_schemas() -> None:
    """Compare projected variants with actual serialized envelopes."""
    data = json.loads(json.dumps(_read("--command", "logs get")))
    fields = data["commands"][0]["request_schema"]["properties"]
    assert fields["limit"]["type"] == "integer", "Incorrect page size type"
    success, error = data["response_schema"]["oneOf"]
    for status in ("accepted", "succeeded"):
        wire = json.loads(
            encode(Success({}, status=status), command="logs.get", request_id="req")
        )
        assert set(success["required"]) == wire.keys(), "Success shape drift"
        assert wire["status"] in success["properties"]["status"]["enum"], (
            "Missing status"
        )
        assert (
            success["properties"]["schema_version"]["const"] == wire["schema_version"]
        ), "Version drift"
    problem = Failure(Exit.INVALID_INPUT, "INVALID_SELECTION", "Unknown selection")
    wire = json.loads(encode(problem, command="", request_id=""))
    assert set(error["required"]) == wire.keys(), "Error shape drift"
    nested = error["properties"]["error"]
    assert set(nested["required"]) == wire["error"].keys(), "Error body drift"
    assert nested["properties"]["retryable"]["type"] == "boolean", (
        "Wrong retryable type"
    )
    assert error["properties"]["status"]["const"] == wire["status"], "Wrong status"
