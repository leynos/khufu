"""Match Podman ignore files and ordered directory exceptions.

The snapshot adapter supplies a no-follow reader. Buildah can descend into an
excluded directory when an exception explicitly names that parent.
"""

import glob
import re
import typing as typ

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


def _unsupported(pattern: str) -> bool:
    """Check the shared subset without cleaning ambiguous path components.

    Returns
    -------
    bool
        True for padding, repeated slashes, dot segments or unsupported globs.
    """
    parts = pattern.split("/")
    return any((
        pattern != pattern.strip(),
        re.fullmatch(r"(?:[\w./*? -]|\[[a-zA-Z0-9_]+\])+", pattern) is None,
        any(part in {"", ".", ".."} for part in parts),
        any("**" in part and part != "**" for part in parts),
    ))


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
    # Buildah handles comments and slashes before trimming. Never silently
    # turn a padded comment or BOM-prefixed path into a different rule.
    for line in content.decode("utf-8").replace("\r\n", "\n").split("\n"):
        if not line or line.startswith("#"):
            continue
        # Permit one root marker, including the observed !./cache exception.
        pattern = re.sub(r"^\.?/", "", line.removeprefix("!")).removesuffix("/")
        if _unsupported(pattern):
            msg = "Unsupported ignore rule"
            raise ValueError(msg)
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
