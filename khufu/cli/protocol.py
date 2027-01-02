"""Own the machine-output boundary for one CLI invocation.

The registry generates a Cyclopts parser from descriptors.COMMANDS and
binds a Request with automatic printing and exits disabled. This module
routes help and errors, passes requests to the supplied operation and uses
schemas.envelope.encode to render Success or Failure on one stream. Concrete
operation dispatch belongs to the caller.
"""

import contextlib
import dataclasses as dc
import re
import secrets
import typing as typ

import cyclopts

from khufu.cli.controls import help_path, options, switch
from khufu.cli.descriptors import COMMANDS, Command
from khufu.cli.help import describe
from khufu.cli.registry import (
    NoOperationError,
    Request,
    build_app,
    parse_request,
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
    request IDs for a protocol witness. Invalid descriptors raise ValueError here,
    before any request is accepted.

    Parameters
    ----------
    operation : Operation
        CLI callback translating a parsed request into a public response.
    request_id_factory : Callable[[], str]
        Supply an opaque request identifier.
    report_error : Callable, optional
        Receive the fixed code, canonical command, stage and request ID.
    items : tuple[Command, ...]
        Descriptors shared by the parser and help, COMMANDS by default.
    """

    operation: Operation
    request_id_factory: cabc.Callable[[], str] = _request_id
    report_error: cabc.Callable[[str, str, str, str], object] | None = None
    items: tuple[Command, ...] = COMMANDS
    app: cyclopts.App = dc.field(init=False)

    def __post_init__(self) -> None:
        """Generate the parser from the same descriptors that help reads."""
        object.__setattr__(self, "app", build_app(self.items))


def _dispatch(
    context: Invocation, argv: tuple[str, ...]
) -> Request | Success | Failure:
    """Classify only parser failures as input errors.

    Returns
    -------
    Request | Success | Failure
        An operation request or a terminal parser response.
    """
    try:
        if {"-h", "--help"}.isdisjoint(options(argv)):
            return parse_request(context.app, argv)
        path = help_path(context.app, context.items, argv)
    except cyclopts.CycloptsError, NoOperationError:
        return _INVALID
    if path is None:
        return _INVALID
    return describe(context.app, context.items, path)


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
    tokens: tuple[str, ...], context: Invocation, *, machine: bool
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
        candidate = context.request_id_factory()
        if type(candidate) is not str or not re.fullmatch(
            r"[a-zA-Z0-9._~-]{1,128}", candidate
        ):
            return _render("", _INTERNAL, machine=machine)
        request_id = candidate
        observer = context.report_error
        parsed = _dispatch(context, tokens)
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

    Notes
    -----
    Invalid command descriptors propagate ValueError before parsing. They are a
    packaging defect, not a fault of this request.
    """
    context = operation if isinstance(operation, Invocation) else Invocation(operation)
    tokens = tuple(argv)
    # Invalid JSON switches still require a machine-readable input error.
    machine = not stdout.isatty() or switch(tokens, "--json") is not False
    try:
        status, message = _response(tokens, context, machine=machine)
    except KeyboardInterrupt:
        status, message = _render("", _INTERRUPTED, machine=machine)
    destination = stdout if status == Exit.SUCCESS else stderr
    destination.write(message + "\n")
    return int(status)
