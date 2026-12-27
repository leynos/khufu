"""Immutable CLI vocabulary shared by the parser and command introspection.

Examples are argv tokens without the executable name. Schema references
identify logical contracts for later schema generation. The Example and
Bindings types and the aligned and example helpers come from khufu.cli.examples.

The parser and khufu.cli.agent_context consume Command records with an Effect
and ordered Parameter entries. During construction, _Inputs.parameters()
resolves required arguments, leaf options, submission controls and common
flags in signature order. The execution, network, local_write and cluster_write
flags describe potential process execution, network access, local changes
and cluster changes independently of the primary effect and dry-run mode.
"""

import dataclasses as dc
import enum
import re
import shlex

from khufu.cli.examples import SMOKE_PLANS, Bindings, Example, aligned, example
from khufu.domain.profiles import BUDGETS, DELIVERIES, SETTINGS


class Effect(enum.StrEnum):
    """Classify a command by its potential effect before any dry run."""

    READ = "read"
    LOCAL = "local-write"
    CLUSTER = "cluster-write"
    DESTRUCTIVE = "destructive"


@dc.dataclass(frozen=True, slots=True)
class Parameter:
    """Describe a named option or a positional identifier."""

    name: str
    flag: str | None
    kind: type[str] | type[bool] | type[int] = str
    choices: tuple[str, ...] = ()


@dc.dataclass(frozen=True, slots=True)
class Command:
    """Describe one leaf without importing the parser or any service."""

    path: tuple[str, ...]
    effect: Effect
    parameters: tuple[Parameter, ...]
    required: frozenset[str]
    submits: bool
    examples: tuple[tuple[str, ...], ...]
    expected: tuple[Bindings, ...] = ((),)
    aliases: tuple[str, ...] = ()
    execution: bool = False
    network: bool = False
    local_write: bool = False
    cluster_write: bool = False

    @property
    def schemas(self) -> tuple[str, str]:
        """The input and result references for this command.

        Returns
        -------
        tuple[str, str]
            Stable logical names, for example doctor.request and doctor.result.
        """
        stem = ".".join(self.path)
        return f"{stem}.request", f"{stem}.result"


_BOOL = ("json", "no-input", "wait", "dry-run", "force", "allow-data-loss", "detail")
_TARGETS = ("app", "plan", "job", "step", "command", "application")
_TEXT = (*_TARGETS, "deliver", "timeout", "wait-timeout", "idempotency-key", "cursor")


def _option(name: str, kind: type[str] | type[bool] | type[int]) -> Parameter:
    """Translate a public spelling into a Python keyword.

    Returns
    -------
    Parameter
        For example, --dry-run binds dry_run.
    """
    return Parameter(name.replace("-", "_"), f"--{name}", kind)


_ID = Parameter("identifier", None)
_PARAMETERS = (
    _ID,
    *(_option(name, bool) for name in _BOOL),
    *(_option(name, str) for name in _TEXT),
    _option("limit", int),
    _option("profile", str),
    *(_option(key.replace("_", "-"), int) for key in BUDGETS),
    Parameter("delivery", "--delivery", choices=DELIVERIES),
    Parameter("suite", "--suite", choices=("contract", "smoke", "integration")),
)
VOCABULARY = {item.name: item for item in _PARAMETERS}
COMMON = ("json", "no_input")
_OBSERVE = ("wait", "wait_timeout")
SUBMISSION = (*_OBSERVE, "timeout", "idempotency_key", "dry_run")
_PAGE = ("limit", "cursor")
_CONTEXT = ("command", "application", "detail", *_PAGE)


@dc.dataclass(frozen=True, slots=True)
class _Inputs:
    """Group each leaf's argument contract with its examples."""

    required: tuple[str, ...] = ()
    options: tuple[str, ...] = ()
    examples: tuple[Example, ...] = (Example(),)
    execution: bool = False
    network: bool = False
    local_write: bool = False
    cluster_write: bool = False

    def parameters(self, *, submits: bool) -> tuple[Parameter, ...]:
        """Resolve leaf options and shared controls in signature order.

        Returns
        -------
        tuple[Parameter, ...]
            Required arguments followed by options and applicable controls.
        """
        controls = _controls(submits=submits)
        names = (*self.required, *self.options, *controls, *COMMON)
        return tuple(VOCABULARY[name] for name in names)


def _controls(*, submits: bool) -> tuple[str, ...]:
    """Collect controls separately from vocabulary checks.

    Returns
    -------
    tuple[str, ...]
        Submission controls for submitting commands.
    """
    return SUBMISSION if submits else ()


_EMPTY = _Inputs()


def _command(
    path: str,
    effect: Effect = Effect.READ,
    inputs: _Inputs = _EMPTY,
    *,
    submits: bool = False,
) -> Command:
    """Attach the common vocabulary and complete each example's path.

    Returns
    -------
    Command
        One descriptor including any shared submission controls.
    """
    tokens = tuple(shlex.split(path))
    return Command(
        tokens,
        effect,
        inputs.parameters(submits=submits),
        frozenset(inputs.required),
        submits,
        tuple((*tokens, *sample.argv) for sample in inputs.examples),
        expected=tuple(sample.expected for sample in inputs.examples),
        execution=inputs.execution or submits,
        network=inputs.network or submits,
        local_write=submits or inputs.local_write,
        cluster_write=inputs.cluster_write or effect == Effect.CLUSTER,
    )


def _identifier(value: str, *, local_write: bool = False) -> _Inputs:
    """Define one required identifier.

    Returns
    -------
    _Inputs
        A positional input with an illustrative binding.
    """
    samples = (example(value, identifier=value),)
    return _Inputs(("identifier",), examples=samples, local_write=local_write)


_FEEDBACK = _Inputs(local_write=True, options=("job", "command"))
_PROFILE_DELETE = _identifier("local", local_write=True)
_PROFILE_WRITE = _Inputs(
    local_write=True,
    required=("identifier",),
    options=SETTINGS,
    examples=(example("local --cpu 2", identifier="local", cpu=2),),
)

COMMANDS = (
    _command("doctor", inputs=_Inputs(execution=True)),
    _command("app list", inputs=_Inputs(options=_PAGE)),
    _command("app get", inputs=_identifier("episodic")),
    _command(
        "plan create",
        Effect.LOCAL,
        inputs=_Inputs(
            local_write=True,
            execution=True,
            required=("app", "suite"),
            options=("dry_run", "profile"),
            examples=SMOKE_PLANS,
        ),
    ),
    _command("plan get", inputs=_identifier("plan_7e4c")),
    _command("environment create", Effect.CLUSTER, submits=True),
    _command(
        "environment update", Effect.CLUSTER, _identifier("env_5c9a"), submits=True
    ),
    _command("environment get", inputs=_identifier("env_5c9a")),
    _command("environment list", inputs=_Inputs(options=_PAGE)),
    _command(
        "environment delete",
        Effect.DESTRUCTIVE,
        inputs=_Inputs(
            required=("identifier",),
            options=("force", "allow_data_loss"),
            cluster_write=True,
            examples=(
                example(
                    "env_5c9a --dry-run --json",
                    identifier="env_5c9a",
                    dry_run=True,
                    json=True,
                ),
                example(
                    "env_5c9a --force --allow-data-loss --wait --json",
                    identifier="env_5c9a",
                    force=True,
                    allow_data_loss=True,
                    wait=True,
                    json=True,
                ),
            ),
        ),
        submits=True,
    ),
    _command(
        "run create",
        Effect.CLUSTER,
        inputs=_Inputs(
            required=("plan",),
            options=("profile",),
            examples=(
                example(
                    "--plan plan_7e4c --idempotency-key ghillie-pr-42-smoke "
                    "--wait --json",
                    plan="plan_7e4c",
                    idempotency_key="ghillie-pr-42-smoke",
                    wait=True,
                    json=True,
                ),
            ),
        ),
        submits=True,
    ),
    _command(
        "jobs get",
        inputs=_Inputs(
            required=("identifier",),
            options=_OBSERVE,
            examples=(
                example(
                    "job_93bd --wait --wait-timeout 60s --json",
                    identifier="job_93bd",
                    wait=True,
                    wait_timeout="60s",
                    json=True,
                ),
            ),
        ),
    ),
    _command("jobs list", inputs=_Inputs(options=_PAGE)),
    _command(
        "jobs cancel",
        Effect.CLUSTER,
        _Inputs(
            required=("identifier",),
            local_write=True,
            execution=True,
            network=True,
            examples=(example("job_93bd", identifier="job_93bd"),),
        ),
    ),
    _command("jobs resume", Effect.CLUSTER, _identifier("job_93bd"), submits=True),
    _command("jobs prune", Effect.DESTRUCTIVE, _Inputs(local_write=True)),
    _command(
        "logs get",
        inputs=_Inputs(
            required=("job",),
            options=("step", *_PAGE),
            examples=(
                example(
                    "--job job_93bd --step application-check --limit 100 --json",
                    job="job_93bd",
                    step="application-check",
                    limit=100,
                    json=True,
                ),
            ),
        ),
    ),
    _command(
        "report get",
        Effect.LOCAL,
        inputs=_Inputs(
            required=("identifier",),
            options=("deliver", *_PAGE),
            local_write=True,
            examples=(
                example(
                    "report_93bd --deliver file:./validation-report.json --json",
                    identifier="report_93bd",
                    deliver="file:./validation-report.json",
                    json=True,
                ),
            ),
        ),
    ),
    _command("endpoint create", Effect.LOCAL, submits=True),
    _command("endpoint get", inputs=_identifier("endpoint_1")),
    _command("endpoint list", inputs=_Inputs(options=_PAGE)),
    _command(
        "endpoint delete", Effect.DESTRUCTIVE, _identifier("endpoint_1"), submits=True
    ),
    _command("profile create", Effect.LOCAL, _PROFILE_WRITE),
    _command("profile update", Effect.LOCAL, _PROFILE_WRITE),
    _command("profile get", inputs=_Inputs(options=("identifier", *SETTINGS))),
    _command("profile list", inputs=_Inputs(options=_PAGE)),
    _command("profile delete", Effect.DESTRUCTIVE, _PROFILE_DELETE),
    _command("feedback create", Effect.LOCAL, _FEEDBACK),
    _command("feedback get", inputs=_identifier("feedback_1")),
    _command("feedback list", inputs=_Inputs(options=_PAGE)),
    _command("agent-context", inputs=_Inputs(options=_CONTEXT)),
    _command("skill-path"),
    _command("tui"),
)


def _validate_path(item: Command) -> None:
    """Reject ambiguous spellings before exposing a parser.

    Raises
    ------
    ValueError
        If the command introduces an alias or invalid path.
    """
    if item.aliases or item.path[:1] == ("local",):
        msg = f"Forbidden command alias: {item.path}"
        raise ValueError(msg)
    if len(item.path) not in {1, 2} or any(
        not re.fullmatch(r"[a-z]+(?:-[a-z]+)*", word) for word in item.path
    ):
        msg = f"Invalid command name: {item.path}"
        raise ValueError(msg)


def _validate_parameters(item: Command) -> None:
    """Check vocabulary and required controls for this leaf.

    Raises
    ------
    ValueError
        If parameters collide, diverge from the vocabulary or omit controls.
    """
    names = {param.name for param in item.parameters}
    if len(names) != len(item.parameters):
        msg = f"Duplicate parameter: {item.path}"
        raise ValueError(msg)
    if not set(item.parameters).issubset(VOCABULARY.values()):
        msg = f"Inconsistent parameter vocabulary: {item.path}"
        raise ValueError(msg)
    if not {*COMMON, *item.required, *_controls(submits=item.submits)} <= names:
        msg = f"Missing parameters: {item.path}"
        raise ValueError(msg)


def validate(item: Command) -> None:
    """Check a descriptor before registration.

    For example, validate(COMMANDS[0]) accepts the doctor descriptor.

    Raises
    ------
    ValueError
        If control metadata is invalid.
    """
    if not aligned(item.examples, item.expected):
        msg = f"Invalid command example: {item.path}"
        raise ValueError(msg)
    if type(item.effect) is not Effect:
        msg = f"Invalid effect: {item.path}"
        raise ValueError(msg)
    if type(item.submits) is not bool:
        msg = f"Invalid submission marker: {item.path}"
        raise ValueError(msg)
    _validate_path(item)
    _validate_parameters(item)
