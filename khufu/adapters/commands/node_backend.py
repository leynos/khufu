"""Observe the local Podman backend inside a previously admitted worker."""

import dataclasses as dc
import hashlib
import json
import typing as typ
from pathlib import Path

from khufu.adapters.doctor import local_engine
from khufu.adapters.host_metadata import directory
from khufu.adapters.host_storage import active_store, default_storage
from khufu.domain import bootstrap

from .creation import current_worker
from .creation_host import check_worker
from .node_inspection import _capture, _podman
from .worker_tools import identities

if typ.TYPE_CHECKING:
    from khufu.domain.environment import Creation

    from .worker_inputs import Worker

_FORMAT = (
    "[{{.Host.Security.Rootless}},{{json .Store.GraphRoot}},"
    "{{json .Store.RunRoot}},{{json .Store.GraphDriverName}}]"
)
_DRIVER = "overlay"


@dc.dataclass(frozen=True, slots=True)
class Root:
    """Canonical directory coordinates without mutable timestamps."""

    path: str
    device: int
    inode: int


def _fingerprint(kind: str, uid: int, root: Root, selection: str) -> str:
    """Bind the owner to one engine resource.

    Returns
    -------
    str
        For example, a replacement inode changes the storage digest.
    """
    fields = [
        f"khufu.podman.{kind}.v1",
        uid,
        root.path,
        root.device,
        root.inode,
        selection,
    ]
    encoding = json.dumps(fields, separators=(",", ":")).encode("ascii")
    return hashlib.sha256(encoding).hexdigest()


def _runtime(worker: Worker) -> Path:
    """Resolve the runtime base from the checked account environment.

    Returns
    -------
    Path
        For example, /run/user/1000 for UID 1000.
    """
    return Path(worker.environment["XDG_RUNTIME_DIR"])


def _root(path: Path, uid: int) -> Root:
    """Record the identity of a private worker directory.

    Returns
    -------
    Root
        Coordinates for the path used by the local engine.

    Raises
    ------
    ValueError
        For example, if a parent redirects to another store.
    """
    if (
        path.resolve(strict=True) != path
        or directory(path, uid, private=True) is not True
    ):
        msg = "Unsafe storage directory"
        raise ValueError(msg)
    info = path.lstat()
    return Root(str(path), info.st_dev, info.st_ino)


def _roots(worker: Worker) -> tuple[Root, Root]:
    """Admit only an existing default local store.

    Returns
    -------
    tuple[Root, Root]
        Persistent and runtime coordinates, in that order.

    Raises
    ------
    ValueError
        For example, when the engine might initialize a new store.
    """
    home = Path(worker.account.home)
    uid = worker.account.uid
    env = worker.environment
    runtime = _runtime(worker)
    if local_engine(home, env) is not True or default_storage(home, env) is not True:
        msg = "Cannot establish default local engine"
        raise ValueError(msg)
    if active_store(home, runtime, uid, env) is not True:
        msg = "Cannot establish active local storage"
        raise ValueError(msg)
    return _root(home / ".local/share/containers/storage", uid), _root(
        runtime / "containers", uid
    )


def _matches(raw: str, graph: str, run: str) -> bool:
    """Compare the complete wire record to independently observed paths.

    Returns
    -------
    bool
        False for a numeric 1 even though Python equates it with True.
    """
    fields = json.loads(raw.encode("latin-1").decode("utf-8"))
    return fields == [True, graph, run, _DRIVER] and fields[0] is True


def _worker(request: Creation) -> Worker:
    """Obtain fresh passwd and process evidence.

    Returns
    -------
    Worker
        A verified process on the requested platform.

    Raises
    ------
    ValueError
        For example, if the machine no longer matches the pinned image.
    """
    worker = current_worker()
    check_worker(worker)
    if worker.platform != request.platform:
        msg = "Unexpected worker platform"
        raise ValueError(msg)
    return worker


async def inspect_backend(request: Creation) -> bootstrap.Backend:
    """Sample ownership while the caller retains the environment lock.

    Returns
    -------
    bootstrap.Backend
        For example, a new runtime inode yields a new connection digest.

    Raises
    ------
    bootstrap.TargetMismatchError
        If either worker sample or the engine projection is inconsistent.
    """
    try:
        worker = _worker(request)
        uid = worker.account.uid
        tools = identities(uid, worker.search_path)
        graph, run = _roots(worker)
        raw = await _capture(
            uid,
            request.platform,
            lambda: _podman("--remote=false", "info", "--format", _FORMAT),
        )
        current = _worker(request)
        unchanged = current == worker and identities(uid, current.search_path) == tools
        if all((
            unchanged,
            _roots(current) == (graph, run),
            _matches(raw, graph.path, run.path),
        )):
            return bootstrap.Backend(
                uid,
                _fingerprint("storage", uid, graph, _DRIVER),
                _fingerprint("connection", uid, run, "--remote=false"),
                local_rootless=True,
            )
    except OSError, ValueError, RecursionError, KeyError:
        pass
    msg = "Cannot establish local backend identity"
    raise bootstrap.TargetMismatchError(msg)
