"""Generate a Cyclopts parser without invoking application operations."""

import dataclasses as dc
import inspect
import re
import typing as typ

import cyclopts

from khufu.cli.descriptors import (
    COMMANDS,
    COMMON,
    SUBMISSION,
    VOCABULARY,
    Command,
    Parameter,
)

if typ.TYPE_CHECKING:
    import collections.abc as cabc


@dc.dataclass(frozen=True, slots=True)
class Request:
    """A parsed intent, never a receipt or authorization."""

    command: Command
    values: dict[str, str | bool | int]


def _validate(item: Command) -> None:
    """Reject ambiguous spellings before exposing a parser.

    Raises
    ------
    ValueError
        If the command introduces an alias or inconsistent options.
    """
    if item.aliases or item.path[:1] == ("local",):
        msg = f"Forbidden command alias: {item.path}"
        raise ValueError(msg)
    if len(item.path) not in {1, 2} or any(
        not re.fullmatch(r"[a-z]+(?:-[a-z]+)*", word) for word in item.path
    ):
        msg = f"Invalid command name: {item.path}"
        raise ValueError(msg)
    names = {param.name for param in item.parameters}
    if len(names) != len(item.parameters):
        msg = f"Duplicate parameter: {item.path}"
        raise ValueError(msg)
    if any(VOCABULARY.get(param.name) != param for param in item.parameters):
        msg = f"Inconsistent parameter vocabulary: {item.path}"
        raise ValueError(msg)
    required = {*COMMON, *item.required}
    if item.submits:
        required.update(SUBMISSION)
    if not required <= names:
        msg = f"Missing parameters: {item.path}"
        raise ValueError(msg)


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
    """
    signature = inspect.Signature([_binding(p, item.required) for p in item.parameters])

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


def _register(items: tuple[Command, ...]) -> cyclopts.App:
    """Register validated paths beneath one root.

    Returns
    -------
    cyclopts.App
        An application whose leaves only construct requests.

    Raises
    ------
    ValueError
        If a leaf collides with another leaf or group.
    """
    app = cyclopts.App(name="khufu", version_flags=())
    groups = {(): app}
    seen = set()
    for item in items:
        _validate(item)
        if item.path in seen or item.path in groups:
            msg = f"Duplicate command: {item.path}"
            raise ValueError(msg)
        parent = item.path[:-1]
        if parent in seen:
            msg = f"Duplicate command: {parent}"
            raise ValueError(msg)
        if parent not in groups:
            group = cyclopts.App(name=parent[0], version_flags=())
            app.command(group)
            groups[parent] = group
        groups[parent].command(_leaf(item), name=item.path[-1])
        seen.add(item.path)
    return app


def parse_request(app: cyclopts.App, tokens: cabc.Sequence[str]) -> Request:
    """Parse ordinary command tokens without printing diagnostics or exiting.

    For example, parsing ["doctor", "--json"] records a JSON request.

    Returns
    -------
    Request
        The command and explicitly bound arguments.

    Raises
    ------
    ValueError
        If help was requested instead of a command.
    """
    function, bound, _ = app.parse_args(tokens, print_error=False, exit_on_error=False)
    if function == app.help_print:
        msg = "Expected an operation, not help"
        raise ValueError(msg)
    return function(*bound.args, **bound.kwargs)


def build_app(items: tuple[Command, ...] = COMMANDS) -> cyclopts.App:
    """Build a parser from validated descriptors and check every example.

    For example, build_app() registers the complete Khufu command tree.

    Returns
    -------
    cyclopts.App
        The generated parser.

    Raises
    ------
    ValueError
        If an example is absent or belongs to a different command.
    """
    app = _register(items)
    for item in items:
        if not item.examples or any(
            parse_request(app, tokens).command is not item for tokens in item.examples
        ):
            msg = f"Invalid command example: {item.path}"
            raise ValueError(msg)
    return app
