"""Read both namespace markers while the caller holds the environment lock."""

import typing as typ

from khufu.adapters import private_kubeconfig
from khufu.adapters.commands import namespace_query, node_inspection, node_transport
from khufu.domain import bootstrap
from khufu.schemas.envelope import Failure

if typ.TYPE_CHECKING:
    import collections.abc as cabc

    from khufu.adapters.commands import ClusterTarget
    from khufu.domain.environment import Creation


async def _query(
    request: Creation, origin: bootstrap.Origin, target: ClusterTarget
) -> str:
    """Issue only the exact private namespace query.

    Returns
    -------
    str
        For example, the canonical namespace UID.
    """
    return await node_inspection._capture(
        origin.backend.uid,
        request.platform,
        lambda: namespace_query(target, "kube-system", uid_only=True),
    )


async def inspect_markers(
    request: Creation,
    origin: bootstrap.Origin,
    target: ClusterTarget,
    inherited: cabc.Mapping[str, str],
) -> tuple[bootstrap.Administrator, bootstrap.Client] | Failure:
    """Compare two fresh observations without publishing readiness.

    Returns
    -------
    tuple | Failure
        Independently sourced markers or an initial selection refusal.

    Raises
    ------
    bootstrap.TargetMismatchError
        For example, a persistent file replacement invalidates the query.
    """
    context = f"kind-{request.environment_id}"
    stamp = private_kubeconfig.select_stamp(target, inherited, context=context)
    if isinstance(stamp, Failure):
        return stamp
    digest = await node_inspection._verified_ca(request, origin, stamp.anchor)
    admin = await node_inspection._admin(request, origin, digest)
    if private_kubeconfig.select_stamp(target, inherited, context=context) != stamp:
        msg = "Private selection changed before query"
        raise bootstrap.TargetMismatchError(msg)
    try:
        uid = await _query(request, origin, target)
    except node_transport.RefusalError as error:
        msg = "Cannot establish private namespace marker"
        raise bootstrap.TargetMismatchError(msg) from error
    except OSError, ValueError:
        uid = ""
    if private_kubeconfig.select_stamp(target, inherited, context=context) != stamp:
        msg = "Private selection changed during query"
        raise bootstrap.TargetMismatchError(msg)
    client = bootstrap.Client(
        stamp.context,
        stamp.anchor.endpoint,
        bootstrap.Marker(stamp.anchor.fingerprint, uid),
    )
    bootstrap.require_markers(admin, client)
    return admin, client
