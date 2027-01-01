"""Exercise the manual Corbusier render comparison without Helm or a cluster.

Keep just the resource identities, app container and optional Secret bindings
from the pinned chart. The real Helm gate remains mandatory.
"""

import typing as typ

import pytest
import yaml

from tests.corbusier_render import check_rendered_contract, load_record, parse_render

_VARIABLES = ("DATABASE_URL", "VALKEY_URL")


def _render(
    *,
    counts: dict[str, int] | None = None,
    change: tuple[str, dict[str, str | bool] | None] | None = None,
) -> list[dict[str, typ.Any]]:
    """Build a minimal render, with optional count or binding changes.

    Returns
    -------
    list[dict[str, typ.Any]]
        Fresh resources with the selected counts, in render order.
    """
    sizes = {"deployments": 1, "containers": 1, "services": 1} | (counts or {})
    env = []
    for name in _VARIABLES:
        ref: dict[str, str | bool] = {
            "name": "probe-name",
            "key": name,
            "optional": True,
        }
        if change and change[0] == name:
            if change[1] is None:
                continue
            ref.update(change[1])
        env.append({"name": name, "valueFrom": {"secretKeyRef": ref}})
    app = {"name": "app", "env": env}
    pod = {"spec": {"containers": [app] * sizes["containers"]}}
    workload: dict[str, typ.Any] = {
        "kind": "Deployment",
        "metadata": {"name": "corbusier"},
        "spec": {"template": pod},
    }
    resources: list[dict[str, typ.Any]] = [
        {"kind": "ServiceAccount", "metadata": {"name": "corbusier"}},
        {"kind": "ConfigMap", "metadata": {"name": "corbusier-config"}},
        {"kind": "Ingress", "metadata": {"name": "corbusier"}},
    ]
    service: dict[str, typ.Any] = {"kind": "Service", "metadata": {"name": "corbusier"}}
    return resources + [service] * sizes["services"] + [workload] * sizes["deployments"]


def _compare(resources: list[dict[str, typ.Any]]) -> None:
    """Parse and compare complete YAML, as the explicit Helm gate does."""
    rendered = parse_render(yaml.safe_dump_all(resources))
    check_rendered_contract(rendered, load_record()["application"])


def test_accept_minimal_render() -> None:
    """The pinned inventory and both probe references must reach acceptance."""
    _compare(_render())


@pytest.mark.parametrize(
    ("document", "diagnostic"),
    [
        ("kind: [", "Helm produced invalid YAML"),
        ("", "Rendered document 2 names no resource"),
        ("text", "Rendered document 2 names no resource"),
        ("metadata: {name: corbusier}", "Rendered document 2 names no resource"),
        ("kind: Service", "Rendered document 2 names no resource"),
        ("{kind: Service, metadata: {}}", "Rendered document 2 names no resource"),
    ],
)
def test_reject_malformed_document(document: str, diagnostic: str) -> None:
    """Name the faulty document instead of raising an indexing error."""
    valid = "{kind: Service, metadata: {name: corbusier}}"
    with pytest.raises(pytest.fail.Exception, match=diagnostic):
        parse_render(f"{valid}\n---\n{document}\n")


@pytest.mark.parametrize("count", [0, 2])
@pytest.mark.parametrize(
    ("resource", "diagnostic"),
    [
        ("deployments", "Expected one Corbusier Deployment"),
        ("containers", "Expected one app container"),
        ("services", "Corbusier rendered resource inventory changed"),
    ],
)
def test_reject_wrong_count(resource: str, diagnostic: str, count: int) -> None:
    """Distinguish a missing or duplicated workload, container or service."""
    with pytest.raises(pytest.fail.Exception, match=diagnostic):
        _compare(_render(counts={resource: count}))


@pytest.mark.parametrize("variable", _VARIABLES)
@pytest.mark.parametrize(
    "replacement",
    [{"name": "different"}, {"key": "wrong"}, {"optional": False}],
)
def test_reject_redirected_reference(
    variable: str, replacement: dict[str, str | bool]
) -> None:
    """Change one property of one reference without disturbing its neighbour."""
    resources = _render(change=(variable, replacement))
    with pytest.raises(
        pytest.fail.Exception, match=f"Wrong rendered Secret binding for {variable}"
    ):
        _compare(resources)


@pytest.mark.parametrize("variable", _VARIABLES)
def test_reject_missing_binding(variable: str) -> None:
    """Both variable names must occur in the application environment."""
    resources = _render(change=(variable, None))
    with pytest.raises(
        pytest.fail.Exception, match=f"Expected one binding for {variable}"
    ):
        _compare(resources)


@pytest.mark.parametrize("source", [None, {}, {"configMapKeyRef": {}}])
def test_reject_missing_secret_reference(source: object) -> None:
    """An existing variable without a Secret reference cannot pass comparison."""
    resources = _render()
    deployment = {item["kind"]: item for item in resources}["Deployment"]
    app = deployment["spec"]["template"]["spec"]["containers"][0]
    app["env"][0]["valueFrom"] = source
    with pytest.raises(
        pytest.fail.Exception, match="Wrong rendered Secret binding for DATABASE_URL"
    ):
        _compare(resources)


_AUXILIARY = ("ServiceAccount", "ConfigMap", "Ingress")


@pytest.mark.parametrize(
    ("kind", "count"),
    [
        *((kind, 1) for kind in ("Deployment", "Service", *_AUXILIARY)),
        *((kind, count) for kind in _AUXILIARY for count in (0, 2)),
    ],
)
def test_reject_inventory_drift(kind: str, count: int) -> None:
    """Reject renamed resources and missing or duplicated auxiliary objects."""
    resources = _render()
    target = next(item for item in resources if item["kind"] == kind)
    resources.remove(target)
    if count == 1:
        target["metadata"]["name"] = "foreign"
    with pytest.raises(
        pytest.fail.Exception, match="Corbusier rendered resource inventory changed"
    ):
        _compare([*resources, *([target] * count)])
