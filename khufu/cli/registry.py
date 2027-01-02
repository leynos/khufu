"""Generate a Cyclopts parser without invoking application operations.

The build_app factory calls validate from khufu.cli.descriptors on COMMANDS
or a supplied tuple of Command descriptors before allocating a Cyclopts app.
Each Parameter contributes one binding. The parse_request adapter returns a
Request. The matches helper in khufu.cli.examples checks parsed values against
the independent expectations in the catalogue.
The CLI protocol owns output routing and shell status.
"""

import dataclasses as dc
import inspect
import typing as typ

import cyclopts

from khufu.cli.descriptors import COMMANDS, Command, Parameter, validate
from khufu.cli.examples import matches
from khufu.domain.profiles import SETTINGS

if typ.TYPE_CHECKING:
    import collections.abc as cabc


@dc.dataclass(frozen=True, slots=True)
class Request:
    """A parsed intent, never a receipt or authorization."""

    command: Command
    values: dict[str, str | bool | int]


def _binding(param: Parameter, required: frozenset[str]) -> inspect.Parameter:
    """Preserve positional-only identifiers and explicit keyword flags.

    Returns
    -------
    inspect.Parameter
        A Cyclopts-annotated binding for the generated signature.
    """
    option = cyclopts.Parameter(
        name=param.flag,
        negative=False,
        choices=param.choices or None,
    )
    kind = (
        inspect.Parameter.KEYWORD_ONLY
        if param.flag
        else inspect.Parameter.POSITIONAL_ONLY
    )
    default = False if param.kind is bool else None
    annotations: dict[type, object] = {
        str: typ.Annotated[str, option],
        bool: typ.Annotated[bool, option],
        int: typ.Annotated[int, option],
    }
    return inspect.Parameter(
        param.name,
        kind,
        default=inspect.Parameter.empty if param.name in required else default,
        annotation=annotations[param.kind],
    )


def _leaf(item: Command) -> cabc.Callable[..., Request]:
    """Build a pure request constructor and its parser-visible signature.

    Returns
    -------
    Callable
        A constructor bound to this descriptor alone.

    Raises
    ------
    ValueError
        If the parameters cannot form a valid signature.
    """
    try:
        signature = inspect.Signature([
            _binding(p, item.required) for p in item.parameters
        ])
    except ValueError as exc:
        msg = f"Invalid parameter order: {item.path}"
        raise ValueError(msg) from exc

    def construct(*args: object, **kwargs: object) -> Request:
        """Bind only the arguments supplied by the caller.

        Returns
        -------
        Request
            The selected command and its typed inputs.
        """
        return Request(item, dict(signature.bind(*args, **kwargs).arguments))

    construct.__dict__["__signature__"] = signature
    return construct


def _folded(path: tuple[str, ...]) -> str:
    """Drop the hyphens that Cyclopts ignores, so doc-tor matches doctor.

    Returns
    -------
    str
        One comparison key for a command or group path.
    """
    return " ".join(path).replace("-", "")


def help_command(
    items: tuple[Command, ...], path: tuple[str, ...], arguments: tuple[str, ...]
) -> tuple[str, ...] | None:
    """Accept a selected path when its supplied arguments are valid.

    Parameters
    ----------
    items : tuple[Command, ...]
        Descriptors from which the parser was built.
    path : tuple[str, ...]
        Declared command names from select_command, or empty for the root.
    arguments : tuple[str, ...]
        Unmodified tokens following the command.

    Returns
    -------
    tuple[str, ...] | None
        The same path, or None for invalid arguments.
    """
    if not arguments:
        return path
    item = next((item for item in items if item.path == path), None)
    if item is None:
        return None
    return path if valid_help_arguments(item, arguments) else None


def valid_help_arguments(item: Command, arguments: tuple[str, ...]) -> bool:
    """Check supplied tokens without requiring every operation input.

    Parameters
    ----------
    item : Command
        Registered leaf supplying the argument converters and choices.
    arguments : tuple[str, ...]
        Tokens following the command path. Missing operation inputs are
        permitted, but supplied arguments must parse without conversion errors.

    Returns
    -------
    bool
        For plan create, --app ghillie suffices but a bare --app does not.
    """
    # Preserve the generated converters and choices even for partial examples.
    leaf = _leaf(dc.replace(item, required=frozenset()))
    parser = cyclopts.App(help_flags=(), version_flags=())
    parser.default(leaf)
    try:
        parser.parse_args(arguments, print_error=False, exit_on_error=False)
    except cyclopts.CycloptsError:
        return False
    return True


def _preflight(items: tuple[Command, ...]) -> None:
    """Validate all definitions and path collisions before parser allocation.

    Raises
    ------
    ValueError
        If descriptors conflict or an example declaration is missing.
    """
    paths = set()
    parents = {item.path[:-1] for item in items}
    groups = set(map(_folded, parents))
    if len(groups) < len(parents):
        msg = "Ambiguous command group: names differ only by hyphens"
        raise ValueError(msg)
    for item in items:
        validate(item)
        path = _folded(item.path)
        if path in paths or path in groups:
            msg = f"Duplicate command: {item.path}"
            raise ValueError(msg)
        paths.add(path)


def _register(items: tuple[Command, ...]) -> cyclopts.App:
    """Register validated paths beneath one root.

    Returns
    -------
    cyclopts.App
        An application whose leaves only construct requests.
    """
    # Materialize every signature before Cyclopts receives any command.
    leaves = [(item, _leaf(item)) for item in items]
    app = cyclopts.App(name="khufu", version_flags=())
    groups = {(): app}
    for item, leaf in leaves:
        parent = item.path[:-1]
        if parent not in groups:
            group = cyclopts.App(name=parent[0], version_flags=())
            app.command(group)
            groups[parent] = group
        groups[parent].command(leaf, name=item.path[-1])
    return app


class NoOperationError(ValueError):
    """The parser selected help in place of a command."""


def select_command(
    app: cyclopts.App, tokens: cabc.Sequence[str]
) -> tuple[tuple[str, ...], tuple[str, ...]]:
    """Split tokens into a declared command path and its remaining arguments.

    Cyclopts 4 ignores case, hyphens and underscores when no command matches
    exactly, which would publish aliases that no descriptor declares. Requests
    and help both select commands here so that neither accepts such an alias.

    Parameters
    ----------
    app : cyclopts.App
        The parser generated by build_app.
    tokens : cabc.Sequence[str]
        Command tokens, for example ["app", "get", "ghillie"].

    Returns
    -------
    tuple[tuple[str, ...], tuple[str, ...]]
        For that example, ("app", "get") and ("ghillie",).

    Raises
    ------
    cyclopts.UnknownCommandError
        If a command token differs from every declared spelling.
    """
    names, groups, arguments = app.parse_commands(tokens)
    # Each name was looked up in the group at its position, starting at the root.
    lookups = zip(names, groups, strict=False)
    folded = [(name, group) for name, group in lookups if name not in group]
    if folded:
        name, group = folded[0]
        raise cyclopts.UnknownCommandError(unused_tokens=[name], app=group)
    return tuple(names), tuple(arguments)


def parse_request(app: cyclopts.App, tokens: cabc.Sequence[str]) -> Request:
    """Parse ordinary command tokens without printing diagnostics or exiting.

    For example, parsing ["doctor", "--json"] records a JSON request.
    Unknown options, missing values and repeated flags propagate
    cyclopts.CycloptsError from the parser, including RepeatArgumentError.
    Command names must match their declared spelling exactly, so DOCTOR and
    skill_path raise cyclopts.UnknownCommandError.

    Returns
    -------
    Request
        The command and explicitly bound arguments.

    Raises
    ------
    NoOperationError
        If help was requested instead of a command.
    """
    select_command(app, tokens)
    function, bound, _ = app.parse_args(tokens, print_error=False, exit_on_error=False)
    if function == app.help_print:
        msg = "Expected an operation, not help"
        raise NoOperationError(msg)
    return function(*bound.args, **bound.kwargs)


def build_app(items: tuple[Command, ...] = COMMANDS) -> cyclopts.App:
    """Build a parser from validated descriptors and check every example.

    For example, build_app() registers the complete Khufu command tree.

    Returns
    -------
    cyclopts.App
        The generated parser.
    """
    _preflight(items)
    app = _register(items)
    for item in items:
        _check_examples(app, item)
    return app


def _check_examples(app: cyclopts.App, item: Command) -> None:
    """Check exact bindings, distinguishing booleans from integers.

    Raises
    ------
    ValueError
        If the parser rejects an example or returns unexpected arguments.
    """
    msg = f"Invalid command example: {item.path}"
    for tokens, expected in zip(item.examples, item.expected, strict=True):
        try:
            request = parse_request(app, tokens)
        except (cyclopts.CycloptsError, ValueError) as exc:
            raise ValueError(msg) from exc
        if request.command is not item or not matches(request.values, expected):
            raise ValueError(msg)


def argument_pointer(exc: Exception) -> str | None:
    """Identify an allowlisted parser field without echoing rejected text.

    Returns
    -------
    str | None
        For example, a failed --cpu conversion points to /cpu.
    """
    argument = getattr(exc, "argument", None)
    key = getattr(getattr(argument, "field_info", None), "name", None)
    return setting_pointer(key)


def setting_pointer(key: object) -> str | None:
    """Map recognized settings to their public locations.

    Returns
    -------
    str | None
        For example, cpu becomes /cpu and unknown input is omitted.
    """
    return f"/{key}" if key in SETTINGS else None
