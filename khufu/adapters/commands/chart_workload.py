"""Select the single supported Pod template for Helm preview.

The manifest verifier passes bounded YAML documents here before inspecting
the selected container's image and Secret projection. Reject unrecognized
resources because their workload and namespace semantics are unknown.
"""

import typing as typ

if typ.TYPE_CHECKING:
    import collections.abc as cabc

_SUPPORTING_RESOURCES = frozenset({
    ("v1", "ServiceAccount"),
    ("v1", "ConfigMap"),
    ("v1", "Service"),
    ("networking.k8s.io/v1", "Ingress"),
})


def _deployment_spec(
    documents: cabc.Iterable[dict[str, typ.Any]], namespace: str
) -> dict[str, typ.Any]:
    """Accept only the workload and supporting resources covered by preview.

    Returns
    -------
    dict[str, typ.Any]
        The Deployment Pod specification from a local Helm render.

    Raises
    ------
    ValueError
        A resource escapes the release namespace or inspection boundary.
    """
    workloads = []
    for item in documents:
        if item.get("metadata", {}).get("namespace", namespace) != namespace:
            raise ValueError
        resource = (item["apiVersion"], item["kind"])
        if resource not in _SUPPORTING_RESOURCES:
            workloads.append(item)
    (workload,) = workloads
    if (workload["apiVersion"], workload["kind"]) != ("apps/v1", "Deployment"):
        raise ValueError
    return workload["spec"]["template"]["spec"]


def application_container(
    documents: cabc.Iterable[dict[str, typ.Any]], namespace: str
) -> dict[str, typ.Any]:
    """Exclude any other container capable of running in the Pod.

    Returns
    -------
    dict[str, typ.Any]
        The sole regular container for image and binding inspection.

    Raises
    ------
    ValueError
        The Pod declares extra containers or an independent image source.
    """
    spec = _deployment_spec(documents, namespace)
    if (
        spec.get("initContainers", []) != []
        or spec.get("ephemeralContainers", []) != []
    ):
        raise ValueError
    _check_volumes(spec.get("volumes", []))
    (container,) = spec["containers"]
    return container


def _check_volumes(volumes: object) -> None:
    """Permit scratch volumes while excluding independent image references.

    Raises
    ------
    ValueError
        A volume declares an image, even with a Never pull policy.
    TypeError
        A volume declaration is malformed.
    """
    if not isinstance(volumes, list):
        raise TypeError
    for volume in volumes:
        if not isinstance(volume, dict):
            raise TypeError
        if "image" in volume:
            raise ValueError
