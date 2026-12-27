"""Render one application outcome through the generated CLI parser."""

import contextlib
import dataclasses as dc
import io
import itertools
import secrets
import typing as typ

import cyclopts

from khufu.cli.descriptors import COMMANDS
from khufu.cli.registry import NoOperationError, Request, build_app, parse_request
from khufu.domain.profiles import SETTINGS
from khufu.schemas.bounds import TOO_LARGE, WIRE_LIMIT, Page, select_page, wire_size
from khufu.schemas.envelope import Exit, Failure, Success, encode

if typ.TYPE_CHECKING:
    import collections.abc as cabc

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


def _invalid_arguments(exc: Exception) -> Failure:
    """Locate a known option without disclosing rejected argument text.

    Returns
    -------
    Failure
        A fixed parser diagnostic with an optional setting pointer.
    """
    argument = getattr(exc, "argument", None)
    key = getattr(getattr(argument, "field_info", None), "name", None)
    if key in SETTINGS:
        return dc.replace(_INVALID, field=f"/{key}")
    return _INVALID


def _dispatch(
    argv: tuple[str, ...], operation: Operation, request_id: str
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
    except (cyclopts.CycloptsError, NoOperationError) as exc:
        return "", _invalid_arguments(exc)
    command = ".".join(request.command.path)
    outcome = operation(request)
    if isinstance(outcome, Page):
        outcome = select_page(outcome, command, request.values, request_id)
    return command, outcome


def _overflow(outcome: Success | Failure) -> tuple[Exit, str]:
    """Preserve the coarse classification even for excessive diagnostic data.

    Returns
    -------
    tuple[Exit, str]
        A bounded error with no sensitive payload.
    """
    error = TOO_LARGE
    if isinstance(outcome, Failure):
        error = Failure(outcome.exit, outcome.code, TOO_LARGE.message)
    document = encode(error, command="", request_id="")
    if wire_size(document) > WIRE_LIMIT:
        error = Failure(error.exit, TOO_LARGE.code, TOO_LARGE.message)
        document = encode(error, command="", request_id="")
    return error.exit, document


def _summary(command: str, outcome: Success, document: str) -> str:
    """Render only the selected page, including its continuation if present.

    Returns
    -------
    str
        Public names for profile lists and the bounded index for agent context.
    """
    if command == "agent-context":
        return document
    if command == "profile.list":
        names = typ.cast("list[str]", outcome.result["items"])
        lines = list(names) or ["No profiles."]
        if outcome.next_cursor:
            lines.append(f"--cursor {outcome.next_cursor}")
        return "\n".join(lines)
    return outcome.summary or f"{command} {outcome.status}"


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
    if machine and wire_size(document) > WIRE_LIMIT:
        return _overflow(outcome)
    if isinstance(outcome, Failure):
        return outcome.exit, document if machine else outcome.message
    return Exit.SUCCESS, document if machine else _summary(command, outcome, document)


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
        request_id = "req_" + secrets.token_hex(8)
        return _render(
            *_dispatch(tokens, operation, request_id),
            machine=machine,
            request_id=request_id,
        )
    return _render("", _INTERNAL, machine=machine)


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
    _write(destination, message, machine=machine)
    return int(status)
