"""Match Podman ignore files and ordered directory exceptions.

The snapshot adapter supplies a no-follow reader. Buildah can descend into an
excluded directory when an exception explicitly names that parent.
"""

import glob
import re
import typing as typ
from pathlib import PurePosixPath

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from pathlib import Path

    from khufu.domain.images import Inputs


def rules(
    root: Path, settings: Inputs, read: cabc.Callable[[Path], bytes]
) -> tuple[bytes, tuple[str, ...]]:
    """Apply observed Podman 5.8.2 precedence with an explicit recipe.

    Returns
    -------
    tuple
        Effective rules and the control paths required by the builder.

    Raises
    ------
    ValueError
        If a recipe or ignore file is a symlink.
    """
    recipe = root / settings.recipe
    if not recipe.is_file() or recipe.resolve() != recipe:
        msg = "Missing or linked build recipe"
        raise ValueError(msg)
    for name in (
        settings.recipe + ".dockerignore",
        settings.recipe + ".containerignore",
        ".containerignore",
        ".dockerignore",
    ):
        path = root / name
        if path.is_symlink():
            msg = "Unexpected ignore link"
            raise ValueError(msg)
        if path.exists():
            return read(path), (settings.recipe, name)
    return b"", (settings.recipe,)


def _padded(raw: str, line: str, pattern: str) -> bool:
    """Refuse padding where Buildah trims slashes before whitespace.

    Returns
    -------
    bool
        True for ambiguous rules such as a space followed by /foo.
    """
    padded_path = "/" in line and raw.removesuffix("\r") != line
    return padded_path or pattern != pattern.strip()


def patterns(content: bytes) -> list[tuple[bool, str, re.Pattern[str]]]:
    """Compile root-relative slash globs with ordered exceptions.

    Returns
    -------
    list
        Include overrides and their compiled path patterns.

    Raises
    ------
    ValueError
        For unsupported escaping or unnormalized paths.
    """
    compiled = []
    for raw in content.decode("utf-8-sig").split("\n"):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        pattern = line.removeprefix("!").strip("/")
        if any((
            not pattern,
            _padded(raw, line, pattern),
            re.fullmatch(r"(?:[\w./*? -]|\[[a-zA-Z0-9_]+\])+", pattern) is None,
            any("**" in part and part != "**" for part in pattern.split("/")),
            ".." in pattern.split("/"),
        )):
            msg = "Unsupported ignore rule"
            raise ValueError(msg)
        pattern = str(PurePosixPath(pattern))
        regex = glob.translate(pattern, recursive=True, include_hidden=True)
        compiled.append((line.startswith("!"), pattern, re.compile(regex)))
    return compiled


def include(relative: str, compiled: list[tuple[bool, str, re.Pattern[str]]]) -> bool:
    """Apply the last rule matching this entry or a containing directory.

    Returns
    -------
    bool
        True by default, including files with no matching rule.

    Raises
    ------
    ValueError
        If a path contains a newline.
    """
    # Python recursive globs cross newlines that Buildah leaves unmatched.
    if "\n" in relative:
        msg = "Unsupported newline in build context path"
        raise ValueError(msg)
    parts = relative.split("/")
    names = ["/".join(parts[:end]) for end in range(1, len(parts) + 1)]
    for allow, _, matcher in reversed(compiled):
        if any(matcher.fullmatch(name) for name in names):
            return allow
    return True


def descend(relative: str, compiled: list[tuple[bool, str, re.Pattern[str]]]) -> bool:
    """Check for an explicit exception below an excluded parent.

    Returns
    -------
    bool
        True for cache with !cache/keep, false with !**/keep.
    """
    return any(allow and text.startswith(relative + "/") for allow, text, _ in compiled)
