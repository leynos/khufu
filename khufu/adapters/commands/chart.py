"""Render a local application chart through the private Helm catalogue.

Use only within a sanitized worker environment over an immutable checkout.
This client-only probe cannot authorize an install or upgrade. It returns a
digest to keep raw chart output and child diagnostics private.
"""

import asyncio
import csv
import dataclasses as dc
import io
import json
import tempfile
import typing as typ

import cuprum

from khufu.adapters.commands import _check_release, _helm
from khufu.adapters.commands.chart_manifest import SecretTarget, verify_manifest
from khufu.adapters.contract import Checkout
from khufu.domain.ledger import Digest
from khufu.domain.releases import BindingError, overrides, permits

if typ.TYPE_CHECKING:
    from pathlib import Path

    from khufu.adapters.commands import ClusterTarget
    from khufu.adapters.commands.chart_manifest import Projection
    from khufu.domain.contract import Chart
    from khufu.domain.image_identity import Imports
    from khufu.domain.image_nodes import Node
    from khufu.domain.releases import Observation, Release, Revision


@dc.dataclass(frozen=True, slots=True)
class Preview:
    """Bind one local chart to the evidence for the selected release."""

    root: Path
    chart: Chart
    target: ClusterTarget
    release: Release
    executor: Digest
    record: Revision | None
    live: Observation | None
    reference: str
    imports: Imports
    current: tuple[Node, ...]
    projection: Projection


def _values_path(path: str) -> str:
    """Preserve one path through Helm's CSV flag parser, including commas.

    Returns
    -------
    str
        A single CSV field, for example 'a,b' becomes '"a,b"'.
    """
    field = io.StringIO(newline="")
    csv.writer(field).writerow([path])
    return field.getvalue().removesuffix("\r\n")


def _arguments(request: Preview) -> tuple[str, ...]:
    """Resolve local inputs, for example refusing a remote chart URL.

    Returns
    -------
    tuple[str, ...]
        A client-only render with explicitly selected namespace and context.
    """
    target = request.target
    release = request.release
    _check_release(target, release.namespace, release.name)
    root = request.root.resolve()
    checkout = Checkout(root)
    checkout.require(request.chart.path, directory=True)
    args = [
        "template",
        release.name,
        str(root / request.chart.path),
        "--dry-run=client",
        "--namespace",
        release.namespace,
        "--kubeconfig",
        target.kubeconfig,
        "--kube-context",
        target.context,
    ]
    for path in request.chart.values:
        checkout.require(path, directory=False)
        args.extend(("--values", _values_path(str(root / path))))
    return tuple(args)


async def render(request: Preview) -> Digest:
    """Render a checked chart locally, for example before reviewing a plan.

    Returns
    -------
    Digest
        Hash of the rendered manifest text.

    Raises
    ------
    BindingError
        For inconsistent ownership, unsafe bindings or failed rendering.
    """
    if not permits(request.release, request.executor, request.record, request.live):
        msg = "Release ownership refused"
        raise BindingError(msg)
    values = overrides(
        request.chart.bindings, request.reference, request.imports, request.current
    )
    args = _arguments(request)
    context = cuprum.ExecutionContext(
        env={
            "KUBECONFIG": request.target.kubeconfig,
            "HELM_KUBECONTEXT": request.target.context,
        }
    )
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8") as stream:
        json.dump(values, stream)
        stream.flush()
        command = _helm(*args, "--values", _values_path(stream.name))
        async with asyncio.timeout(30):
            result = await command.run(context=context)
    manifest = result.stdout or ""
    if result.exit_code != 0 or not manifest.strip():
        msg = "Chart rendering failed"
        raise BindingError(msg)
    verify_manifest(
        manifest,
        request.imports.export.name,
        SecretTarget(request.release.namespace, request.reference),
        request.projection,
    )
    return Digest.of(manifest.encode())
