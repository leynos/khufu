"""Send a frozen, public Cluster configuration to the approved kind operation.

The worker calls create after it has recorded intent. The creation_host adapter
rechecks tool selection and observations against the domain Creation. A Cuprum
pipeline feeds the catalogue's _kind command without inheriting selectors or
recording child output. A zero exit still needs bootstrap authentication.
"""

import asyncio

import cuprum

from khufu.adapters.commands import ClusterTarget, _kind
from khufu.adapters.commands.creation_host import revalidate
from khufu.domain.environment import Creation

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
    await revalidate(request)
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
