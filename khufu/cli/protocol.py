"""Own the machine-output boundary for one CLI invocation.

The registry generates a Cyclopts parser from descriptors.COMMANDS and
binds a Request with automatic printing and exits disabled. This module
routes help and errors, passes requests to the supplied operation and uses
schemas.envelope.encode to render Success or Failure on one stream. Concrete
operation dispatch belongs to the caller.
"""

import contextlib
import dataclasses as dc
import io
import itertools
import re
import secrets
import typing as typ

import cyclopts

from khufu.cli.descriptors import COMMANDS
from khufu.cli.registry import (
    NoOperationError,
    Request,
    build_app,
    help_command,
    parse_request,
    select_command,
)
from khufu.schemas.envelope import Exit, Failure, Success, encode

if typ.TYPE_CHECKING:
    import collections.abc as cabc

type Operation = cabc.Callable[[Request], Success | Failure]

_INVALID = Failure(
    Exit.INVALID_INPUT,
    "INVALID_ARGUMENTS",
    "Invalid command or arguments. Check command help.",
    suggested_argv=("khufu", "--help"),
)
_INTERNAL = Failure(Exit.INTERNAL, "INTERNAL_ERROR", "Could not produce a response.")
_INTERRUPTED = Failure(
    Exit.CLIENT_INTERRUPTED, "CLIENT_INTERRUPTED", "Client interrupted."
)


def _request_id() -> str:
    """Generate an opaque request identifier.

    Returns
    -------
    str
        A req_ prefix and sixteen hexadecimal characters.
    """
    return "req_" + secrets.token_hex(8)


@dc.dataclass(frozen=True, slots=True)
class Invocation:
    """Own a generated parser and the effects for one CLI caller.

    For example, Invocation(check, request_id_factory=lambda: "req_sample") fixes
    request IDs for a protocol witness. The parser always uses COMMANDS.

    Parameters
    ----------
    operation : Operation
        CLI callback translating a parsed request into a public response.
    request_id_factory : Callable[[], str]
        Supply an opaque request identifier.
    report_error : Callable, optional
        Receive the fixed code, canonical command, stage and request ID.
    """

    operation: Operation
    request_id_factory: cabc.Callable[[], str] = _request_id
    report_error: cabc.Callable[[str, str, str, str], object] | None = None
    app: cyclopts.App = dc.field(default_factory=build_app, init=False)


def _options(argv: tuple[str, ...]) -> tuple[str, ...]:
    """Return possible flags, excluding literal identifiers after the delimiter.

    Returns
    -------
    tuple[str, ...]
        For example, ("app", "get", "--", "-h") yields ("app", "get").
    """
    return tuple(itertools.takewhile(lambda arg: arg != "--", argv))


def _switch(argv: tuple[str, ...], flag: str) -> bool | None:
    """Read one global switch using the same boolean grammar as the registry.

    Returns
    -------
    bool | None
        False when absent or disabled, True when enabled, and None for an
        invalid assignment or duplicate, such as --json --json=false.
    """
    matches = [arg for arg in _options(argv) if arg.partition("=")[0] == flag]
    if not matches:
        return False
    if len(matches) != 1:
        return None
    _, assigned, value = matches[0].partition("=")
    if not assigned:
        return True
    try:
        return cyclopts.convert(bool, [value])
    except cyclopts.CycloptsError:
        return None


_HELP_CONTROLS = frozenset({"--json", "--no-input"})


def _help_control(token: str) -> bool:
    """Recognize global controls even in assigned form.

    Returns
    -------
    bool
        True for --json=false, for example.
    """
    return token.partition("=")[0] in _HELP_CONTROLS


def _help_position(argv: tuple[str, ...]) -> int | None:
    """Validate the help switch, global controls and suffix.

    Returns
    -------
    int | None
        For example, --help --json has position zero, while --help app fails.
    """
    if "--" in argv or argv.count("-h") + argv.count("--help") != 1:
        return None
    if any(_switch(argv, flag) is None for flag in _HELP_CONTROLS):
        return None
    position = argv.index("-h" if "-h" in argv else "--help")
    if any(not _help_control(arg) for arg in argv[position + 1 :]):
        return None
    return position


def _after_path(tokens: tuple[str, ...], length: int) -> tuple[str, ...]:
    """Remove a command path that global controls may precede or interrupt.

    Keeping the controls in place lets the command's own parser refuse one that
    stands where an option value is required.

    Returns
    -------
    tuple[str, ...]
        For --no-input app get ghillie and a length of two, --no-input ghillie.
    """
    names = [at for at, arg in enumerate(tokens) if not _help_control(arg)][:length]
    return tuple(arg for at, arg in enumerate(tokens) if at not in names)


def _help_path(app: cyclopts.App, argv: tuple[str, ...]) -> tuple[str, ...] | None:
    """Resolve the registered prefix and check supplied help arguments.

    Returns
    -------
    tuple[str, ...] | None
        For example, doctor --help --json=true selects doctor. Invalid
        controls return None, distinct from an empty root command path.

    Notes
    -----
    An undeclared command spelling propagates cyclopts.UnknownCommandError.
    """
    position = _help_position(argv)
    if position is None:
        return None
    tokens = argv[:position]
    path, arguments = select_command(app, tokens)
    is_group = all(item.path != path for item in COMMANDS)
    if is_group and arguments:
        # Group and root help also accept global controls before the path.
        bare = tuple(arg for arg in tokens if not _help_control(arg))
        path, arguments = select_command(app, bare)
        if arguments:
            arguments = _after_path(tokens, len(path))
    return help_command(path, arguments)


def _help(app: cyclopts.App, argv: tuple[str, ...]) -> Success | Failure:
    """Describe only known command paths, never echoing unknown input.

    Returns
    -------
    Success | Failure
        Public command vocabulary or a fixed input error.
    """
    path = _help_path(app, argv)
    if path is None:
        return _INVALID
    names = [" ".join(item.path) for item in COMMANDS if item.path[: len(path)] == path]
    if not names:
        return _INVALID
    if not any(item.path == path for item in COMMANDS):
        return Success({"commands": names}, summary="Commands\n" + "\n".join(names))
    stream = io.StringIO()
    console = type(app.console)(
        file=stream, force_terminal=False, color_system=None, width=100
    )
    app.help_print(path, console=console)
    help_text = stream.getvalue().rstrip()
    return Success({"commands": names, "help": help_text}, summary=help_text)


def _dispatch(app: cyclopts.App, argv: tuple[str, ...]) -> Request | Success | Failure:
    """Classify only parser failures as input errors.

    Returns
    -------
    Request | Success | Failure
        An operation request or a terminal parser response.
    """
    try:
        if {"-h", "--help"}.intersection(_options(argv)):
            return _help(app, argv)
        return parse_request(app, argv)
    except cyclopts.CycloptsError, NoOperationError:
        return _INVALID


def _render(
    command: str, outcome: Success | Failure, *, machine: bool, request_id: str = ""
) -> tuple[Exit, str]:
    """Serialize before selecting the destination so errors cannot mix channels.

    Returns
    -------
    tuple[Exit, str]
        A shell exit and complete message.
    """
    document = encode(outcome, command=command, request_id=request_id)
    if isinstance(outcome, Failure):
        return outcome.exit, document if machine else outcome.message
    summary = outcome.summary or f"{command} {outcome.status}"
    return Exit.SUCCESS, document if machine else summary


def _response(
    tokens: tuple[str, ...],
    operation: Operation | Invocation,
    *,
    machine: bool,
) -> tuple[Exit, str]:
    """Contain ordinary application faults without exposing exception text.

    Returns
    -------
    tuple[Exit, str]
        A complete response, falling back to a fixed internal error.
    """
    command = ""
    stage = "parse"
    observer = None
    request_id = ""
    with contextlib.suppress(Exception):
        context = (
            operation if isinstance(operation, Invocation) else Invocation(operation)
        )
        candidate = context.request_id_factory()
        if type(candidate) is not str or not re.fullmatch(
            r"[a-zA-Z0-9._~-]{1,128}", candidate
        ):
            return _render("", _INTERNAL, machine=machine)
        request_id = candidate
        observer = context.report_error
        parsed = _dispatch(context.app, tokens)
        if isinstance(parsed, Request):
            command = ".".join(parsed.command.path)
            stage = "operation"
            outcome = context.operation(parsed)
        else:
            command = "help"
            outcome = parsed
        stage = "render"
        return _render(command, outcome, machine=machine, request_id=request_id)
    if observer is not None:
        with contextlib.suppress(Exception):
            observer(_INTERNAL.code, command, stage, request_id)
    return _render("", _INTERNAL, machine=machine)


def invoke(
    argv: cabc.Sequence[str],
    operation: Operation | Invocation,
    *,
    stdout: typ.TextIO,
    stderr: typ.TextIO,
) -> int:
    """Invoke an operation with a parsed request and publish one response.

    For example, invoke(["doctor"], check, stdout=out, stderr=err) returns
    zero if check returns Success. Operations supply public data only and
    never write to either stream.

    Parameters
    ----------
    argv : Sequence[str]
        Command and arguments excluding the executable name.
    operation : Operation or Invocation
        CLI callback or a reusable parser with its caller-supplied effects.
    stdout : TextIO
        Success destination. Redirected output always uses JSON.
    stderr : TextIO
        Destination for the single diagnostic on failure.

    Returns
    -------
    int
        The shell classification, including 130 for client interruption.
    """
    tokens = tuple(argv)
    # Invalid JSON switches still require a machine-readable input error.
    machine = not stdout.isatty() or _switch(tokens, "--json") is not False
    try:
        status, message = _response(tokens, operation, machine=machine)
    except KeyboardInterrupt:
        status, message = _render("", _INTERRUPTED, machine=machine)
    destination = stdout if status == Exit.SUCCESS else stderr
    destination.write(message + "\n")
    return int(status)
