"""Read global switches and help paths from raw command tokens.

The protocol needs the output mode before parsing, and help must accept partial
commands that the generated parser refuses. These functions therefore inspect
the tokens directly, and use the registry to select and check commands.
"""

import itertools
import typing as typ

import cyclopts

from khufu.cli.registry import help_command, select_command

if typ.TYPE_CHECKING:
    from khufu.cli.descriptors import Command


def options(argv: tuple[str, ...]) -> tuple[str, ...]:
    """Return possible flags, excluding literal identifiers after the delimiter.

    Returns
    -------
    tuple[str, ...]
        For example, ("app", "get", "--", "-h") yields ("app", "get").
    """
    return tuple(itertools.takewhile(lambda arg: arg != "--", argv))


def switch(argv: tuple[str, ...], flag: str) -> bool | None:
    """Read one global switch using the same boolean grammar as the registry.

    Returns
    -------
    bool | None
        False when absent or disabled, True when enabled, and None for an
        invalid assignment or duplicate, such as --json --json=false.
    """
    matches = [arg for arg in options(argv) if arg.partition("=")[0] == flag]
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


_CONTROLS = frozenset({"--json", "--no-input"})


def _is_control(token: str) -> bool:
    """Recognize global controls even in assigned form.

    Returns
    -------
    bool
        True for --json=false, for example.
    """
    return token.partition("=")[0] in _CONTROLS


def _help_position(argv: tuple[str, ...]) -> int | None:
    """Validate the help switch, global controls and suffix.

    Returns
    -------
    int | None
        For example, --help --json has position zero, while --help app fails.
    """
    if "--" in argv or argv.count("-h") + argv.count("--help") != 1:
        return None
    if any(switch(argv, flag) is None for flag in _CONTROLS):
        return None
    position = argv.index("-h" if "-h" in argv else "--help")
    if any(not _is_control(arg) for arg in argv[position + 1 :]):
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
    names = [at for at, arg in enumerate(tokens) if not _is_control(arg)][:length]
    return tuple(arg for at, arg in enumerate(tokens) if at not in names)


def help_path(
    app: cyclopts.App, items: tuple[Command, ...], argv: tuple[str, ...]
) -> tuple[str, ...] | None:
    """Resolve the registered prefix and check supplied help arguments.

    Parameters
    ----------
    app : cyclopts.App
        The parser that build_app generated from items.
    items : tuple[Command, ...]
        The same descriptors, used to check arguments after a command.
    argv : tuple[str, ...]
        Raw tokens containing a help switch.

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
    is_group = all(item.path != path for item in items)
    if is_group and arguments:
        # Group and root help also accept global controls before the path.
        bare = tuple(arg for arg in tokens if not _is_control(arg))
        path, arguments = select_command(app, bare)
        if arguments:
            arguments = _after_path(tokens, len(path))
    return help_command(items, path, arguments)
