"""Own the machine-output boundary for one CLI invocation.

The registry generates a Cyclopts parser from descriptors.COMMANDS and
binds a Request with automatic printing and exits disabled. This module
routes help and errors, passes requests to the supplied operation and uses
schemas.envelope.encode to render Success or Failure on one stream. Concrete
operation dispatch belongs to the caller.

Route Page outcomes through the command layer and khufu.schemas.bounds using
the same request identity for selection and encoding. Enforce the wire limit
on the complete machine response and preserve failure classifications.
"""

import contextlib
import dataclasses as dc
import enum
import io
import itertools
import re
import secrets
import typing as typ

import cyclopts

from khufu.cli.descriptors import COMMANDS
from khufu.cli.paging import resolve_response
from khufu.cli.registry import (
    NoOperationError,
    Request,
    argument_pointer,
    build_app,
    help_command,
    parse_request,
    select_command,
)
from khufu.schemas.bounds import TOO_LARGE, WIRE_LIMIT, Page, wire_size
from khufu.schemas.envelope import Exit, Failure, Success, encode

if typ.TYPE_CHECKING:
    import collections.abc as cabc

type _Reporter = cabc.Callable[[str, str, str, str], object]
type Operation = cabc.Callable[[Request], Success | Failure | Page]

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


class StorageFault(enum.Enum):
    """Fixed private categories for the optional invocation observer."""

    UNSAFE = "PROFILE_UNSAFE"
    IO = "PROFILE_IO"
    UNCERTAIN = "PROFILE_UNCERTAIN"


@dc.dataclass(frozen=True, slots=True, kw_only=True)
class StorageFailure(Failure):
    """Pair a public refusal with one non-serialized observer category."""

    fault: StorageFault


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
    report_error: _Reporter | None = None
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
        controls return None, distinct from an empty root command path. An
        undeclared spelling propagates cyclopts.UnknownCommandError.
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
    except (cyclopts.CycloptsError, NoOperationError) as exc:
        return dc.replace(_INVALID, field=argument_pointer(exc))


def _observe(
    observer: _Reporter | None, code: str, identity: _Identity, stage: str
) -> None:
    """Correlate a classified fault without exposing arguments or exception text."""
    if observer is not None:
        with contextlib.suppress(Exception):
            observer(code, identity.command, stage, identity.request_id)


def _overflow(outcome: Success | Failure) -> Failure:
    """Preserve the coarse classification even for excessive diagnostic data.

    Returns
    -------
    Failure
        A bounded error with no sensitive payload.
    """
    error = TOO_LARGE
    if isinstance(outcome, Failure):
        error = Failure(outcome.exit, outcome.code, TOO_LARGE.message)
    document = encode(error, command="", request_id="")
    if wire_size(document) > WIRE_LIMIT:
        error = Failure(error.exit, TOO_LARGE.code, TOO_LARGE.message)
    return error


class _Identity(typ.NamedTuple):
    """Keep the canonical command and its public request identifier together."""

    command: str = ""
    request_id: str = ""


def _render(
    identity: _Identity,
    outcome: Success | Failure,
    *,
    machine: bool,
) -> tuple[Exit, str, str]:
    """Serialize before selecting the destination so errors cannot mix channels.

    Returns
    -------
    tuple[Exit, str, str]
        Exit, complete message and final failure code (empty on success).
    """
    command, request_id = identity
    document = encode(outcome, command=command, request_id=request_id)
    if machine and wire_size(document) > WIRE_LIMIT:
        outcome = _overflow(outcome)
        document = encode(outcome, command=command, request_id=request_id)
    if isinstance(outcome, Failure):
        return outcome.exit, document if machine else outcome.message, outcome.code
    summary = outcome.summary or f"{command} {outcome.status}"
    return Exit.SUCCESS, document if machine else summary, ""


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
    identity = _Identity()
    stage = "parse"
    observer = None
    with contextlib.suppress(Exception):
        context = (
            operation if isinstance(operation, Invocation) else Invocation(operation)
        )
        request_id = context.request_id_factory()
        if type(request_id) is not str or not re.fullmatch(
            r"[a-zA-Z0-9._~-]{1,128}", request_id
        ):
            return _render(identity, _INTERNAL, machine=machine)[:2]
        identity = _Identity(request_id=request_id)
        observer = context.report_error
        parsed = _dispatch(context.app, tokens)
        if isinstance(parsed, Request):
            identity = _Identity(".".join(parsed.command.path), request_id)
            stage = "operation"
            outcome = context.operation(parsed)
            match outcome:
                case StorageFailure(fault=StorageFault()):
                    _observe(observer, outcome.fault.value, identity, "storage")
            stage = "render"
            outcome = resolve_response(parsed, identity.command, outcome, request_id)
        else:
            identity = _Identity("help", request_id)
            stage = "render"
            outcome = parsed
        status, message, code = _render(identity, outcome, machine=machine)
        if status == Exit.INTERNAL and code in {
            TOO_LARGE.code,
            "CONTINUATION_UNAVAILABLE",
        }:
            _observe(observer, code, identity, stage)
        return status, message
    _observe(observer, _INTERNAL.code, identity, stage)
    return _render(_Identity(), _INTERNAL, machine=machine)[:2]


def _write(destination: typ.TextIO, message: str, *, machine: bool) -> None:
    """Frame machine bytes independently of text encoding and newline policy.

    Text-only sinks such as StringIO receive the same document and one LF.
    """
    framed = message + "\n"
    buffer = getattr(destination, "buffer", None) if machine else None
    if buffer is None:
        destination.write(framed)
    else:
        buffer.write(framed.encode("utf-8"))
        buffer.flush()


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
        status, message, _ = _render(_Identity(), _INTERRUPTED, machine=machine)
    destination = stdout if status == Exit.SUCCESS else stderr
    _write(destination, message, machine=machine)
    return int(status)
