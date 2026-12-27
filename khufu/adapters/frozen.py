"""Private, content-addressed staging for rootless Podman builds."""

import dataclasses as dc
import glob
import os
import re
import shutil
import stat
import typing as typ
import uuid
from pathlib import Path

from khufu.adapters.commands.images import image_build, inspect_image
from khufu.domain.images import Entry, ImagePlan, Inputs, StaleBuildError, fingerprint

if typ.TYPE_CHECKING:
    import collections.abc as cabc


def _bytes(path: Path) -> bytes:
    """Refuse final-component link swaps while reading input bytes.

    Returns
    -------
    bytes
        A regular file's exact contents.
    """
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        return stream.read()


def _rules(root: Path, settings: Inputs) -> bytes:
    """Apply observed Podman 5.8.2 precedence with an explicit recipe.

    Returns
    -------
    bytes
        The first effective ignore file, or empty rules.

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
            return _bytes(path)
    return b""


def _patterns(rules: bytes) -> list[tuple[bool, re.Pattern[str]]]:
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
    patterns = []
    for raw in rules.decode("utf-8-sig").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        pattern = line.removeprefix("!").strip("/")
        if any((not pattern, "\\" in pattern, ".." in pattern.split("/"))):
            msg = "Unsupported ignore rule"
            raise ValueError(msg)
        regex = glob.translate(pattern, recursive=True, include_hidden=True)
        patterns.append((line.startswith("!"), re.compile(regex)))
    return patterns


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
        return Entry(relative, "file", mode, _bytes(path))
    msg = "Special build input"
    raise ValueError(msg)


def _raise(error: OSError) -> typ.Never:
    """Avoid silently omitting inaccessible paths.

    Raises
    ------
    StaleBuildError
        A directory could not be enumerated.
    """
    raise StaleBuildError from error


def _include(relative: str, patterns: list[tuple[bool, re.Pattern[str]]]) -> bool:
    """Apply the last matching exception to a normalized entry.

    Returns
    -------
    bool
        True unless excluded by the effective file.
    """
    return next(
        (allow for allow, pattern in reversed(patterns) if pattern.fullmatch(relative)),
        True,
    )


def _entries(root: Path, rules: bytes) -> cabc.Iterator[Entry]:
    """Traverse deterministically without following directory symlinks.

    Yields
    ------
    Entry
        Only retained directory and file records.
    """
    patterns = _patterns(rules)
    for directory, dirs, files in root.walk(on_error=_raise):
        dirs.sort()
        for name in sorted(dirs + files):
            relative = (directory / name).relative_to(root).as_posix()
            if _include(relative, patterns):
                yield _entry(root, relative)
            elif name in dirs:
                dirs.remove(name)


def _copy(stage: Path, entries: cabc.Iterable[Entry]) -> cabc.Iterator[Entry]:
    """Hash the very same bytes written into the private stage.

    Yields
    ------
    Entry
        Each copied item.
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
        yield item
    for directory, mode in reversed(directories):
        directory.chmod(mode)


def _digest(root: Path, settings: Inputs, *, staged: bool) -> str:
    """Include added stage entries even if they would ordinarily be ignored.

    Returns
    -------
    str
        Exact versioned fingerprint.
    """
    rules = _rules(root, settings)
    return fingerprint(settings, rules, _entries(root, b"" if staged else rules))


def _verify_identity(plan: ImagePlan, iid: Path) -> str:
    """Compare the image ID file with an independent tagged-image lookup.

    Returns
    -------
    str
        Canonical sha256 identifier.

    Raises
    ------
    RuntimeError
        The local tag does not resolve to the ID that Podman produced.
    """
    identity = _bytes(iid).decode("ascii").strip().removeprefix("sha256:")
    check = inspect_image(plan).run_sync()
    if not re.fullmatch(r"[0-9a-f]{64}", identity) or check.exit_code:
        msg = "Unconfirmed build identity"
        raise RuntimeError(msg)
    if identity != (check.stdout or "").strip().removeprefix("sha256:"):
        msg = "Image identity mismatch"
        raise RuntimeError(msg)
    return "sha256:" + identity


@dc.dataclass(frozen=True, slots=True)
class Frozen:
    """A private build reservation. Never serialize its filesystem locations."""

    source: Path
    stage: Path
    plan: ImagePlan

    @property
    def archive(self) -> Path:
        """Reserve without exporting an archive.

        Returns
        -------
        Path
            Job-private future destination.
        """
        return self.stage.parent / "image.tar"

    def verify(self) -> None:
        """Recompute both fingerprints without replacing either input.

        Raises
        ------
        StaleBuildError
            For drift, unreadable content or a changed reservation.
        """
        settings = self.plan.parameters
        expected = self.plan.fingerprint
        try:
            reservation = (
                self.stage.parent.name,
                self.stage.resolve(),
                self.stage.name,
            )
            if reservation != (self.plan.nonce, self.stage, expected):
                raise StaleBuildError
            actual = (
                _digest(self.source, settings, staged=False),
                _digest(self.stage, settings, staged=True),
            )
            if actual != (expected, expected):
                raise StaleBuildError
        except (OSError, ValueError) as error:
            msg = "Build input changed"
            raise StaleBuildError(msg) from error

    def build(self) -> str | None:
        """Run one verified build and independently confirm its local ID.

        Returns
        -------
        str | None
            Canonical image ID or definite build failure.

        Raises
        ------
        StaleBuildError
            The reservation already holds a result.
        """
        command = image_build(self.plan, self.stage)
        iid = self.stage.parent / "iid"
        if os.path.lexists(iid):
            raise StaleBuildError
        self.verify()
        if command.run_sync(capture=False).exit_code:
            return None
        return _verify_identity(self.plan, iid)


def freeze(source: Path, workspace: Path, settings: Inputs) -> Frozen:
    """Create one private reservation outside the source tree.

    Returns
    -------
    Frozen
        A verified staged plan for one asynchronous job.

    Raises
    ------
    ValueError
        The workspace would contaminate the build context.
    """
    source = source.resolve(strict=True)
    workspace = workspace.resolve(strict=True)
    if workspace.is_relative_to(source):
        msg = "Workspace inside context"
        raise ValueError(msg)
    owner = workspace / uuid.uuid4().hex
    owner.mkdir(mode=0o700)
    complete = False
    try:
        temporary = owner / "pending"
        temporary.mkdir()
        rules = _rules(source, settings)
        digest = fingerprint(settings, rules, _copy(temporary, _entries(source, rules)))
        stage = temporary.rename(owner / digest)
        frozen = Frozen(source, stage, ImagePlan(digest, owner.name, settings))
        frozen.verify()
        complete = True
        return frozen
    finally:
        if not complete:
            shutil.rmtree(owner)
