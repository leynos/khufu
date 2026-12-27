"""Render one application outcome through the generated CLI parser."""

import contextlib
import io
import itertools
import secrets
import typing as typ

import cyclopts

from khufu.cli.descriptors import COMMANDS
from khufu.cli.registry import NoOperationError, Request, build_app, parse_request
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


def _options(argv: tuple[str, ...]) -> tuple[str, ...]:
    """Return possible flags, excluding literal identifiers after the delimiter.

    Returns
    -------
    tuple[str, ...]
        For example, ("app", "get", "--", "-h") yields ("app", "get").
    """
    return tuple(itertools.takewhile(lambda arg: arg != "--", argv))


def _help(argv: tuple[str, ...]) -> Success | Failure:
    """Describe only known command paths, never echoing unknown input.

    Returns
    -------
    Success | Failure
        Public command vocabulary or a fixed input error.
    """
    path = tuple(
        token for token in argv if token not in {"--json", "--no-input", "-h", "--help"}
    )
    names = [" ".join(item.path) for item in COMMANDS if item.path[: len(path)] == path]
    if not names:
        return _INVALID
    if not any(item.path == path for item in COMMANDS):
        return Success({"commands": names}, summary="Commands\n" + "\n".join(names))
    app = build_app()
    stream = io.StringIO()
    console = type(app.console)(
        file=stream, force_terminal=False, color_system=None, width=100
    )
    app.help_print(path, console=console)
    help_text = stream.getvalue().rstrip()
    return Success({"commands": names, "help": help_text}, summary=help_text)


def _dispatch(
    argv: tuple[str, ...], operation: Operation
) -> tuple[str, Success | Failure]:
    """Classify only parser failures as input errors.

    Returns
    -------
    tuple[str, Success | Failure]
        The canonical operation name and public result.
    """
    if {"-h", "--help"}.intersection(_options(argv)):
        return "help", _help(argv)
    app = build_app()
    try:
        request = parse_request(app, argv)
    except cyclopts.CycloptsError, NoOperationError:
        return "", _INVALID
    return ".".join(request.command.path), operation(request)


def _render(
    command: str, outcome: Success | Failure, *, machine: bool
) -> tuple[Exit, str]:
    """Serialize before selecting the destination so errors cannot mix channels.

    Returns
    -------
    tuple[Exit, str]
        A shell exit and complete message.
    """
    request_id = "" if isinstance(outcome, Failure) else "req_" + secrets.token_hex(8)
    document = encode(outcome, command=command, request_id=request_id)
    if isinstance(outcome, Failure):
        return outcome.exit, document if machine else outcome.message
    summary = outcome.summary or f"{command} {outcome.status}"
    return Exit.SUCCESS, document if machine else summary


def _response(
    tokens: tuple[str, ...], operation: Operation, *, machine: bool
) -> tuple[Exit, str]:
    """Contain ordinary application faults without exposing exception text.

    Returns
    -------
    tuple[Exit, str]
        A complete response, falling back to a fixed internal error.
    """
    with contextlib.suppress(Exception):
        return _render(*_dispatch(tokens, operation), machine=machine)
    return _render("", _INTERNAL, machine=machine)


def invoke(
    argv: cabc.Sequence[str],
    operation: Operation,
    *,
    stdout: typ.TextIO,
    stderr: typ.TextIO,
) -> int:
    """Invoke an operation with a parsed request and publish one response.

    For example, invoke(["doctor"], check, stdout=out, stderr=err) returns
    zero if check returns Success. Operations supply public data only and
    never write to either stream.

    Returns
    -------
    int
        The shell classification, including 130 for client interruption.
    """
    tokens = tuple(argv)
    machine = not stdout.isatty() or any(
        token.partition("=")[0] == "--json" for token in _options(tokens)
    )
    try:
        status, message = _response(tokens, operation, machine=machine)
    except KeyboardInterrupt:
        status, message = _render("", _INTERRUPTED, machine=machine)
    destination = stdout if status == Exit.SUCCESS else stderr
    destination.write(message + "\n")
    return int(status)
