"""Present help for a resolved command path as a public outcome."""

import io
import typing as typ

from khufu.schemas.envelope import Success

if typ.TYPE_CHECKING:
    import cyclopts

    from khufu.cli.descriptors import Command


def describe(
    app: cyclopts.App, items: tuple[Command, ...], path: tuple[str, ...]
) -> Success:
    """Describe a path from help_path without echoing supplied input.

    Parameters
    ----------
    app : cyclopts.App
        The parser that build_app generated from items.
    items : tuple[Command, ...]
        The same descriptors, supplying the command vocabulary.
    path : tuple[str, ...]
        A declared command or group, or empty for the root.

    Returns
    -------
    Success
        For ("app",), the names beneath it. For ("doctor",), that name and the
        generated help text.
    """
    names = [" ".join(item.path) for item in items if item.path[: len(path)] == path]
    if all(item.path != path for item in items):
        return Success({"commands": names}, summary="Commands\n" + "\n".join(names))
    stream = io.StringIO()
    console = type(app.console)(
        file=stream, force_terminal=False, color_system=None, width=100
    )
    app.help_print(path, console=console)
    help_text = stream.getvalue().rstrip()
    return Success({"commands": names, "help": help_text}, summary=help_text)
