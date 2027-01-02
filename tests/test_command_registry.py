"""Exercise the design's command inventory independently of registration.

Compare khufu.cli.descriptors with independent effect and submission
expectations. Exercise the generated khufu.cli.registry parser against
published examples and malformed input without dispatching operations.
"""

import dataclasses as dc
import typing as typ

import pytest
from cyclopts import App, CycloptsError
from cyclopts.exceptions import RepeatArgumentError
from hypothesis import given as generate
from hypothesis import strategies as st
from pytest_bdd import given, parsers, scenarios, then, when

from khufu.cli import registry
from khufu.cli.descriptors import COMMANDS, Effect
from khufu.cli.registry import Request, build_app, parse_request

if typ.TYPE_CHECKING:
    from syrupy.assertion import SnapshotAssertion

READS = (
    "doctor",
    "app list",
    "app get",
    "plan get",
    "environment get",
    "environment list",
    "jobs get",
    "jobs list",
    "logs get",
    "endpoint get",
    "endpoint list",
    "profile get",
    "profile list",
    "feedback get",
    "feedback list",
    "agent-context",
    "skill-path",
    "tui",
)
WRITES = (
    "plan create",
    "profile create",
    "profile update",
    "feedback create",
    "report get",
)
DELETES = ("profile delete", "jobs prune")
SUBMISSIONS = (
    "environment create",
    "environment update",
    "run create",
    "jobs resume",
    "endpoint create",
    "endpoint delete",
    "environment delete",
)
EXPECTED = {
    **dict.fromkeys(READS, Effect.READ),
    **dict.fromkeys(WRITES, Effect.LOCAL),
    **dict.fromkeys(DELETES, Effect.DESTRUCTIVE),
    **dict.fromkeys(SUBMISSIONS, Effect.CLUSTER),
    "endpoint create": Effect.LOCAL,
    "jobs cancel": Effect.CLUSTER,
    "environment delete": Effect.DESTRUCTIVE,
    "endpoint delete": Effect.DESTRUCTIVE,
}


def test_complete_surface() -> None:
    """Compare every effect and submission contract with the independent table."""
    effects = {" ".join(item.path): item.effect for item in COMMANDS}
    assert effects == EXPECTED, "Missing or misclassified command"
    assert len(effects) == len(COMMANDS), "Duplicate command"
    for item in COMMANDS:
        flags = {param.flag for param in item.parameters}
        assert {"--json", "--no-input"} <= flags, "Missing common options"
        assert item.submits == (" ".join(item.path) in SUBMISSIONS), "Wrong job mode"
        if item.submits:
            required = {
                "--wait",
                "--wait-timeout",
                "--timeout",
                "--dry-run",
                "--idempotency-key",
            }
            assert required <= flags, "Missing job controls"


def test_examples() -> None:
    """Every leaf must preserve its own typed example and common switches."""
    app = build_app()
    for item in COMMANDS:
        assert item.examples, "Provide at least one usable invocation"
        for tokens in item.examples:
            request = parse_request(app, tokens)
            assert request.command is item, "Example selected the wrong command"
            types = {param.name: param.kind for param in item.parameters}
            actual = {name: type(value) for name, value in request.values.items()}
            assert actual.items() <= types.items(), "Wrong binding"
            augmented = [*tokens, "--no-input"]
            if "--json" not in tokens:
                augmented.append("--json")
            values = parse_request(app, augmented).values
            assert values["json"] is True, "JSON switch ignored"
            assert values["no_input"] is True, "Non-interactive switch ignored"


@pytest.mark.parametrize(
    ("argv", "expected"),
    [
        (
            (
                "run create --plan plan_7e4c --idempotency-key ghillie-pr-42-smoke "
                "--wait --json"
            ),
            {
                "plan": "plan_7e4c",
                "idempotency_key": "ghillie-pr-42-smoke",
                "wait": True,
                "json": True,
            },
        ),
        (
            "jobs get job_93bd --wait --wait-timeout 60s --json",
            {
                "identifier": "job_93bd",
                "wait": True,
                "wait_timeout": "60s",
                "json": True,
            },
        ),
        (
            "logs get --job job_93bd --step application-check --limit 100 --json",
            {
                "job": "job_93bd",
                "step": "application-check",
                "limit": 100,
                "json": True,
            },
        ),
        (
            "report get report_93bd --deliver file:./validation-report.json --json",
            {
                "identifier": "report_93bd",
                "deliver": "file:./validation-report.json",
                "json": True,
            },
        ),
        (
            "environment delete env_5c9a --dry-run --json",
            {"identifier": "env_5c9a", "dry_run": True, "json": True},
        ),
        (
            "environment delete env_5c9a --force --allow-data-loss --wait --json",
            {
                "identifier": "env_5c9a",
                "force": True,
                "allow_data_loss": True,
                "wait": True,
                "json": True,
            },
        ),
    ],
)
def test_design_examples(argv: str, expected: dict[str, object]) -> None:
    """Preserve values and meaning for each recovery and mutation example."""
    request = parse_request(build_app(), argv.split())
    assert request.values == expected, "Example did not round trip"


@pytest.mark.parametrize(
    "argv",
    [
        "local doctor",
        "doctor --engine podman",
        "doctor --provider kind",
        "doctor --no-json",
        "run create --plan x --no-wait",
        "run create",
        "plan create --app x --suite invalid",
        "jobs get",
        "jobs get a b",
        "jobs get a --timeout 1s",
        "doctor --extra",
        "logs get --job x --limit oops",
        # Cyclopts would fold case and separators onto declared commands.
        "skill_path",
        "skillpath",
        "DOCTOR",
        "DOCTOR --help",
        "JOBS list",
        "jobs List",
        "plan cre-ate --app x --suite smoke",
    ],
)
def test_silent_error(argv: str, capsys: pytest.CaptureFixture[str]) -> None:
    """Parsing must not print or exit, even on invalid input."""
    _reject_silently(build_app(), argv.split(), capsys)


@pytest.mark.parametrize(
    "repeated", ["--suite contract", "--suite smoke", "--app ghillie", "--json"]
)
def test_repeated_flags(repeated: str, capsys: pytest.CaptureFixture[str]) -> None:
    """Reject ambiguous scalar options and repeated switches before dispatch."""
    parser = build_app()
    tokens = ["plan", "create", "--app", "episodic", "--suite", "smoke", "--json"]
    with pytest.raises(RepeatArgumentError):
        parse_request(parser, [*tokens, *repeated.split()])
    assert capsys.readouterr() == ("", ""), "Duplicate flag leaked diagnostics"


def _reject_silently(
    parser: App, tokens: list[str], capsys: pytest.CaptureFixture[str]
) -> None:
    """Require rejection without presentation on either stream."""
    with pytest.raises(CycloptsError):
        parse_request(parser, tokens)
    assert capsys.readouterr() == ("", ""), "Parser leaked diagnostics"


@pytest.mark.parametrize(
    ("change", "diagnostic"),
    [
        ({"path": ()}, "Invalid command name"),
        ({"path": ("Bad_Name",)}, "Invalid command name"),
        ({"path": ("local", "doctor")}, "Forbidden command alias"),
        ({"aliases": ("check",)}, "Forbidden command alias"),
        ({"parameters": COMMANDS[0].parameters * 2}, "Duplicate parameter"),
        ({"submits": True}, "Missing parameters"),
        ({"examples": (("tui",),)}, "Invalid command example"),
        ({"examples": ()}, "Invalid command example"),
    ],
)
def test_invalid_descriptor(change: dict[str, object], diagnostic: str) -> None:
    """An invalid leaf cannot hide behind an unrelated valid leaf."""
    broken = dc.replace(COMMANDS[0], **change)
    with pytest.raises(ValueError, match=diagnostic):
        build_app((broken, COMMANDS[-1]))


def test_duplicate_path() -> None:
    """Refuse collisions instead of silently replacing a leaf."""
    with pytest.raises(ValueError, match="Duplicate command"):
        build_app((COMMANDS[0], COMMANDS[0]))


@generate(st.from_regex(r"--bad-[a-z]{1,14}", fullmatch=True))
def test_inconsistent_flag(flag: str) -> None:
    """Renaming a shared option on a single leaf must fail at load."""
    _reject_parameter({"flag": flag})


@pytest.mark.parametrize(
    "change",
    [
        {"kind": str},
        {"choices": ("bad",)},
        {"flag": "--engine"},
        {"flag": "--provider"},
    ],
)
def test_bad_parameter(change: dict[str, object]) -> None:
    """Shared meanings include the spelling, type and domain of each option."""
    _reject_parameter(change)


def _reject_parameter(change: dict[str, object]) -> None:
    """Mutate one option while keeping the shared vocabulary intact."""
    item = COMMANDS[0]
    first, *rest = item.parameters
    broken = dc.replace(item, parameters=(dc.replace(first, **change), *rest))
    with pytest.raises(ValueError, match="Inconsistent parameter vocabulary"):
        build_app((broken,))


scenarios("features/command_registry.feature")


@given("a generated parser", target_fixture="parser")
def generated_parser() -> App:
    """Construct the parser.

    Returns
    -------
    App
    """
    return build_app()


@when(parsers.parse("I parse {tokens}"), target_fixture="intent")
def parse_example(parser: App, tokens: str) -> Request:
    """Bind the example without effects.

    Returns
    -------
    Request
    """
    return parse_request(parser, tokens.split())


@then(parsers.parse("the smoke plan names {name}"))
def check_plan(intent: Request, name: str) -> None:
    """Ensure the parser identifies the intended application."""
    assert intent.command.path == ("plan", "create"), "Wrong leaf"
    assert intent.values == {"app": name, "suite": "smoke", "json": True}, (
        "Wrong arguments"
    )


@then("the job timeout is distinct from the observer timeout")
def check_timeout(intent: Request) -> None:
    """Do not shorten the job because a waiter expires."""
    pair = intent.values["timeout"], intent.values["wait_timeout"]
    assert pair == ("9m", "30s"), "Job and observer timeouts changed"


@then("the provider alias fails without output")
def check_alias(parser: App, capsys: pytest.CaptureFixture[str]) -> None:
    """Prohibit silent compatibility aliases."""
    _reject_silently(parser, ["doctor", "--provider", "kind"], capsys)


@then("root and nested help are available without dispatch")
def check_help(
    parser: App, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Only invoke the parser's selected help routine."""

    def unexpected_request(*_args: object) -> None:
        """Fail if a generated leaf runs during help."""
        pytest.fail("Help dispatched a command")

    monkeypatch.setattr(registry, "Request", unexpected_request)
    for prefix, term in [([], "doctor"), (["plan", "create"], "--suite")]:
        fn, bound, _ = parser.parse_args([*prefix, "--help"])
        assert fn == parser.help_print, "Expected help handler"
        fn(*bound.args, **bound.kwargs)
        assert term in capsys.readouterr().out, "Expected generated help"


def test_metadata(snapshot: SnapshotAssertion) -> None:
    """Keep introspection references and suite vocabulary stable."""
    records = {item.path: item for item in COMMANDS}
    plan = records["plan", "create"]
    suite = next(p for p in plan.parameters if p.name == "suite")
    assert "smoke" in suite.choices, "Smoke unavailable"
    assert (
        plan.schemas,
        suite.choices,
        records["run", "create"].schemas,
    ) == snapshot, "Unexpected contract change"


@generate(
    st.sampled_from(("doctor", "jobs get job_1", "run create --plan plan_1")),
    st.lists(
        st.from_regex(r"--bogus-[a-z]{2,6}", fullmatch=True), min_size=1, max_size=3
    ),
)
def test_unknown_tokens(path: str, invalid: list[str]) -> None:
    """Every command class must reject extra options before execution."""
    with pytest.raises(CycloptsError):
        parse_request(_APP, [*path.split(), *invalid])


_APP = build_app()


def test_help_is_not_a_request() -> None:
    """Help belongs to the presentation layer."""
    with pytest.raises(ValueError, match="Expected an operation"):
        parse_request(_APP, ["--help"])


@pytest.mark.parametrize("leaf_first", [True, False])
def test_command_group_collision(*, leaf_first: bool) -> None:
    """Reject a leaf hiding a group regardless of registration order."""
    leaf = COMMANDS[0]
    nested = dc.replace(leaf, path=(*leaf.path, "get"))
    items = (leaf, nested) if leaf_first else (nested, leaf)
    with pytest.raises(ValueError, match="Duplicate command"):
        build_app(items)
