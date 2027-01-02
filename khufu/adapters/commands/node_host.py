"""Run bounded local Podman reads as one verified worker.

A Host holds the effects that an inspection needs: the worker lookup, the tool
check, the command factory and the deadline. Production code assembles it from
the installed adapters, and tests supply controlled replacements.
"""

import asyncio
import dataclasses as dc
import typing as typ

from khufu.adapters.commands import node_transport
from khufu.adapters.commands.creation_host import check_worker

if typ.TYPE_CHECKING:
    import collections.abc as cabc

    import cuprum

    from khufu.adapters.commands.worker_inputs import Worker

LIMIT = 16384


@dc.dataclass(frozen=True, slots=True)
class Host:
    """Supply the effects of one inspection without caching any observation."""

    worker: cabc.Callable[[], Worker]
    tools: cabc.Callable[[int, str], object]
    command: cabc.Callable[..., cuprum.SafeCmd]
    seconds: float = 5

    def authorize(self, uid: int, platform: str) -> None:
        """Check a fresh worker, for example host.authorize(1000, "linux/amd64").

        Raises
        ------
        node_transport.RefusalError
            If the account or platform differs from the attributed node's.

        Notes
        -----
        WorkerPolicyError propagates for an unexpected environment or tool, and
        WorkerInspectionError when the host cannot be read.
        """
        worker = self.worker()
        check_worker(worker)
        if uid != worker.account.uid or platform != worker.platform:
            raise node_transport.RefusalError("worker")
        self.tools(uid, worker.search_path)

    async def read(self, uid: int, platform: str, *arguments: str) -> str:
        """Authorize the worker again, then run one local Podman command.

        Returns
        -------
        str
            One bounded projection, for example the container identity.

        Notes
        -----
        RefusalError propagates from the worker check and the transport.
        """
        self.authorize(uid, platform)
        command = self.command("--remote=false", *arguments)
        return await node_transport.read(command, asyncio.timeout(self.seconds), LIMIT)
