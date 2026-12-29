"""Read and stage the same ordered build entries for hashing and Podman.

Resolve selection through image_ignore before copying. The reservation adapter
compares this view with a full traversal of its private stage.
"""

import os
import stat
import typing as typ
from pathlib import Path

from khufu.adapters import image_ignore
from khufu.domain.images import Entry, fingerprint

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    import socket

    from khufu.domain.images import Inputs


def read_file(path: Path) -> bytes:
    """Refuse final-component link swaps while reading input bytes.

    Returns
    -------
    bytes
        A regular file's exact contents.
    """
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        return stream.read()


def _link(root: Path, path: Path) -> bytes:
    """Preserve the literal target, including repeated path separators.

    Returns
    -------
    bytes
        Link text, without path normalization.

    Raises
    ------
    ValueError
        If this target escapes the root.
    """
    parent = os.open(path.parent, os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        target = os.readlink(path.name, dir_fd=parent)
    finally:
        os.close(parent)
    if Path(target).is_absolute() or not path.resolve().is_relative_to(root):
        msg = "Unsafe link"
        raise ValueError(msg)
    return target.encode()


def _entry(root: Path, relative: str) -> Entry:
    """Preserve file type, mode and literal in-tree symlink targets.

    Returns
    -------
    Entry
        One canonical filesystem entry.

    Raises
    ------
    ValueError
        If a link escapes the root or the type is unsupported.
    """
    path = root / relative
    metadata = path.lstat()
    mode = stat.S_IMODE(metadata.st_mode)
    if stat.S_ISLNK(metadata.st_mode):
        return Entry(relative, "link", mode, _link(root, path))
    if stat.S_ISDIR(metadata.st_mode):
        return Entry(relative, "directory", mode)
    if stat.S_ISREG(metadata.st_mode):
        return Entry(relative, "file", mode, read_file(path))
    msg = "Special build input"
    raise ValueError(msg)


def _raise(error: OSError) -> typ.Never:
    """Propagate the original failure instead of skipping unreadable paths."""
    raise error


def _controls(required: tuple[str, ...]) -> set[Path]:
    """Retain the recipe and effective rules even below ignored directories.

    Returns
    -------
    set[Path]
        Required files and the paths needed to reach them.
    """
    selected = {Path(name) for name in required}
    for control in required:
        selected.update(Path(control).parents)
    return selected


def _selected(
    root: Path, rules: bytes, required: tuple[str, ...]
) -> cabc.Iterator[Path]:
    """Retain parents only when they or a descendant are selected.

    Yields
    ------
    Path
        Deterministic parent-first paths, without following directory links.
    """
    compiled = image_ignore.patterns(rules)
    ordered = []
    selected = _controls(required)
    for directory, dirs, files in root.walk(on_error=_raise):
        dirs.sort()
        for name in sorted(dirs + files):
            path = (directory / name).relative_to(root)
            relative = path.as_posix()
            ordered.append(path)
            if path in selected or image_ignore.include(relative, compiled):
                selected.update(path.parents)
                selected.add(path)
            elif name in dirs and not image_ignore.descend(relative, compiled):
                dirs.remove(name)
    yield from (path for path in ordered if path in selected)


def entries(
    root: Path, rules: bytes, required: tuple[str, ...] = ()
) -> cabc.Iterator[Entry]:
    """Read selected records from the original directory.

    Yields
    ------
    Entry
        One literal record per selected path.
    """
    for path in _selected(root, rules, required):
        yield _entry(root, path.as_posix())


def copy_entries(
    stage: Path, entries: cabc.Iterable[Entry], *, channel: socket.socket | None = None
) -> None:
    """Finish the copy and restore directory modes before fingerprinting.

    Raises
    ------
    ValueError
        The supervisor did not release the first closed file.
    """
    directories = []
    for item in entries:
        target = stage / item.path
        match item.kind:
            case "directory":
                target.mkdir()
                directories.append((target, item.mode))
            case "link":
                target.symlink_to(item.payload.decode())
            case "file":
                target.write_bytes(item.payload)
                target.chmod(item.mode)
                if channel is not None:
                    channel.sendall(stage.parent.name.encode())
                    if channel.recv(2) != b"+":
                        msg = "Stage not released"
                        raise ValueError(msg)
                    channel = None
    for directory, mode in reversed(directories):
        directory.chmod(mode)


def digest(root: Path, settings: Inputs, *, staged: bool) -> str:
    """Include added stage entries even if they would ordinarily be ignored.

    Returns
    -------
    str
        Exact versioned fingerprint.

    Unreadable inputs propagate OSError. Invalid controls, patterns or
    entry types propagate ValueError.
    """
    rules, required = image_ignore.rules(root, settings, read_file)
    records = entries(root, b"" if staged else rules, required)
    return fingerprint(settings, rules, records)


def changes(stage: Path) -> dict[Path, int]:
    """Detect writes undone before the post-build fingerprint check.

    Returns
    -------
    dict
        Linux change times for each staged object, including directories.
    """
    result = {stage: stage.lstat().st_ctime_ns}
    for directory, dirs, files in stage.walk(on_error=_raise):
        for name in dirs + files:
            path = directory / name
            result[path] = path.lstat().st_ctime_ns
    return result
