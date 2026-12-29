"""Send a frozen, public Cluster configuration to the approved kind operation.

The worker calls create after it has recorded intent. The creation_host adapter
rechecks tool selection and observations against the domain Creation. A Cuprum
pipeline feeds the catalogue's _kind command without inheriting selectors or
recording child output. A zero exit still needs bootstrap authentication.
"""

import asyncio
import os
import pwd
import typing as typ

import cuprum

from khufu.adapters import doctor
from khufu.adapters.commands import ClusterTarget, _kind
from khufu.adapters.commands.creation_host import probe_and_revalidate
from khufu.adapters.commands.worker_inputs import (
    Account,
    Worker,
    WorkerInspectionError,
    worker_environment,
)
from khufu.domain.environment import Creation

if typ.TYPE_CHECKING:
    import collections.abc as cabc

    from khufu.domain.preflight import Readings


def current_worker() -> Worker:
    """Gather the invoking account, process environment and machine platform.

    Returns
    -------
    Worker
        Explicit host inputs including the required executable search path.

    Raises
    ------
    WorkerInspectionError
        If system account or platform discovery fails.
    """
    try:
        uid = os.geteuid()
        entry = pwd.getpwuid(uid)
        machine = os.uname().machine
    except KeyError, OSError:
        msg = "Cannot inspect worker account or platform"
        raise WorkerInspectionError(msg) from None
    account = Account(uid, entry.pw_name, entry.pw_dir)
    platform = "linux/amd64" if machine == "x86_64" else "unsupported"
    return Worker(account, os.environ, worker_environment(account)["PATH"], platform)


async def host_readings(worker: Worker) -> Readings:
    """Collect passive evidence and run only doctor's admitted probes.

    Returns
    -------
    Readings
        Fresh observations for this worker.
    """
    source = doctor.collect(worker.account.uid, worker.environment)
    return await doctor.inspect_async(source)


async def check_worker(request: Creation) -> None:
    """Compose the production worker inputs before constructing a pipeline."""
    await probe_and_revalidate(request, current_worker(), host_readings)


_PRINTF = cuprum.Program("printf")
_INPUT = cuprum.ProjectSettings(
    name="khufu-kind-input",
    programs=(_PRINTF,),
    documentation_locations=(),
    noise_rules=(),
)
_printf = cuprum.sh.make(_PRINTF, catalogue=cuprum.ProgramCatalogue(projects=(_INPUT,)))
_DEADLINE = 300


async def create(request: Creation, private: str) -> int:
    """Run the fixed cluster command inside a sanitized worker.

    Returns
    -------
    int
        First failing stage status, or zero pending authentication.

    Raises
    ------
    ValueError
        If inherited variables or a target could redirect the operation.

    Examples
    --------
    Use `await create(request, "/private/config")` only after committed intent.
    """
    if type(request) is not Creation:
        msg = "Unexpected worker environment or creation request"
        raise ValueError(msg)
    target = ClusterTarget(private, "kind-" + request.environment_id)
    return await _create(request, target, current_worker(), host_readings)


async def _create(
    request: Creation,
    target: ClusterTarget,
    worker: Worker,
    probe: cabc.Callable[[Worker], cabc.Awaitable[Readings]],
) -> int:
    """Revalidate the supplied worker before invoking the fixed pipeline.

    For example, a changed host reading prevents even the printf stage.

    Returns
    -------
    int
        The first failing stage status, or zero pending authentication.
    """
    await probe_and_revalidate(request, worker, probe)
    command = _kind(
        "create",
        "cluster",
        "--name",
        request.environment_id,
        "--config",
        "-",
        "--wait",
        "180s",
        "--image",
        request.node,
        "--kubeconfig",
        target.kubeconfig,
        "--retain",
    )
    pipeline = cuprum.Pipeline((_printf("%s", request.configuration), command))
    context = cuprum.ExecutionContext(env={"KIND_EXPERIMENTAL_PROVIDER": "podman"})
    async with asyncio.timeout(_DEADLINE):
        result = await pipeline.run(context=context, capture=False, echo=False)
    return next((stage.exit_code for stage in result.stages if stage.exit_code), 0)
