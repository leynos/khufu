"""Exercise only client rendering, never cluster mutation or target selection."""

import asyncio
import dataclasses as dc
import json
import secrets
import stat
import typing as typ
from pathlib import Path

import pytest
from cmd_mox import CmdMox

from khufu.adapters.commands import ClusterTarget
from khufu.adapters.commands.chart import Preview, render
from khufu.adapters.commands.chart_manifest import (
    Projection,
    SecretTarget,
    verify_manifest,
)
from khufu.domain.contract import Chart
from khufu.domain.ledger import Digest
from khufu.domain.releases import BindingError
from khufu.ports.contract import SourceError
from tests.test_chart_bindings import _FIELDS
from tests.test_image_identity import _imports
from tests.test_release_ownership import _EXECUTOR, _LEDGER, _SEEN, _TARGET

if typ.TYPE_CHECKING:
    from cmd_mox import Invocation


@pytest.fixture
def preview(tmp_path: Path) -> Preview:
    """Supply private client selectors and a local checkout with spaces.

    Returns
    -------
    Preview
        A controlled release request.
    """
    (tmp_path / "chart path").mkdir()
    (tmp_path / "local,settings.yaml").touch()
    imports = _imports()
    return Preview(
        tmp_path,
        Chart("chart path", ("local,settings.yaml",), _FIELDS),
        ClusterTarget(str(tmp_path / "kubeconfig"), "kind-preview"),
        _TARGET,
        _EXECUTOR,
        _LEDGER,
        _SEEN,
        "app-local",
        imports,
        imports.nodes,
        Projection("DATABASE_URL", "database-url"),
    )


@pytest.mark.parametrize("status", [0, 1])
def test_render(
    preview: Preview, status: int, capsys: pytest.CaptureFixture[str]
) -> None:
    """Capture a real shim invocation and verify temporary file lifetime."""
    manifest = json.dumps({
        **json.loads(_manifest(preview)),
        "metadata": {"namespace": preview.release.namespace},
    })
    canary = secrets.token_hex(32)
    paths: list[Path] = []
    values: list[dict[str, object]] = []

    def inspect(call: Invocation) -> tuple[str, str, int]:
        """Read the private override while the child holds its argument.

        Returns
        -------
        tuple[str, str, int]
            Controlled manifest, diagnostic and exit code.
        """
        path = Path(call.args[-1])
        paths.append(path)
        if stat.S_IMODE(path.stat().st_mode) == 0o600:
            values.append(json.loads(path.read_text(encoding="utf-8")))
        return manifest, canary, status

    expected = (
        "template",
        "ghillie",
        str(preview.root / "chart path"),
        "--dry-run=client",
        "--namespace",
        "sandbox",
        "--kubeconfig",
        preview.target.kubeconfig,
        "--kube-context",
        "kind-preview",
        "--values",
        f'"{preview.root / "local,settings.yaml"}"',
        "--values",
    )
    with CmdMox() as mox:
        helm = (
            mox
            .mock("helm")
            .with_env({
                "KUBECONFIG": preview.target.kubeconfig,
                "HELM_KUBECONTEXT": preview.target.context,
            })
            .runs(inspect)
        )
        mox.replay()
        if status:
            with pytest.raises(BindingError) as error:
                asyncio.run(render(preview))
            assert canary not in str(error.value), "Child output escaped"
        else:
            actual = asyncio.run(render(preview))
            assert actual == Digest.of(manifest.encode()), "Wrong render"
    (path,) = paths
    (call,) = helm.invocations
    assert tuple(call.args) == (*expected, str(path)), "Incorrect Helm arguments"
    assert not path.exists(), "Leaked override file"
    (document,) = values
    assert document["existingSecretName"] == "app-local", "Wrong Secret reference"
    assert canary not in str(capsys.readouterr()), "Captured child output"


@pytest.mark.parametrize(
    "fault", ["flux", "unknown", "foreign", "stale", "name", "escape"]
)
def test_no_dispatch(preview: Preview, fault: str) -> None:
    """Require refusal before any child command on contradictory evidence."""
    if fault == "escape":
        with pytest.raises(ValueError, match="Invalid application requirement"):
            dc.replace(preview.chart, path="../chart")
        (preview.root / "escape").symlink_to(preview.root.parent)
    options = {
        "flux": dc.replace(preview, live=dc.replace(_SEEN, flux_absent=False)),
        "unknown": dc.replace(preview, record=None),
        "foreign": dc.replace(preview, executor=Digest.of(b"foreign")),
        "stale": dc.replace(preview, current=()),
        "name": dc.replace(preview, reference="--option"),
        "escape": dc.replace(preview, chart=dc.replace(preview.chart, path="escape")),
    }
    with CmdMox() as mox:
        helm = mox.mock("helm").times(0)
        mox.replay()
        failure = SourceError if fault == "escape" else BindingError
        with pytest.raises(failure):
            asyncio.run(render(options[fault]))
        assert not helm.invocations, "Unexpected Helm command"


def test_empty_manifest(preview: Preview) -> None:
    """An empty chart cannot become a successful preview by exiting zero."""
    with CmdMox() as mox:
        mox.mock("helm").returns(stdout="  \n", exit_code=0)
        mox.replay()
        with pytest.raises(BindingError, match="Chart rendering failed"):
            asyncio.run(render(preview))


def _manifest(request: Preview) -> str:
    """Produce a single application Deployment.

    Returns
    -------
    str
        Direct or whole-Secret input for controlled render checks.
    """
    app = {
        "name": "app",
        "image": request.imports.export.name,
        "imagePullPolicy": "Never",
    }
    reference = {"name": request.reference}
    binding: dict[str, object]
    if request.projection.key is None:
        binding = {"envFrom": [{"secretRef": reference}]}
    else:
        source = {**reference, "key": "database-url", "optional": False}
        binding = {
            "env": [{"name": "DATABASE_URL", "valueFrom": {"secretKeyRef": source}}]
        }
    template = {"spec": {"containers": [{**app, **binding}]}}
    return json.dumps({
        "apiVersion": "apps/v1",
        "kind": "Deployment",
        "spec": {"template": template},
    })


@pytest.mark.parametrize("nested", [False, True], ids=["episodic", "ghillie"])
@pytest.mark.parametrize(
    "fault", ["image", "policy", "reference", "shape", "duplicate", "optional"]
)
def test_ignored_values(preview: Preview, fault: str, *, nested: bool) -> None:
    """A successful Helm exit must not certify ignored or shadowed overrides."""
    if nested:
        path = "secrets.existingSecretName"
        fields = dc.replace(_FIELDS, application_secret=path)
        preview = dc.replace(
            preview,
            chart=dc.replace(preview.chart, bindings=fields),
            projection=Projection("GHILLIE_DATABASE_URL", None),
        )
    valid = _manifest(preview)
    image = preview.imports.export.name
    verify_manifest(
        valid,
        image,
        SecretTarget(preview.release.namespace, preview.reference),
        preview.projection,
    )
    mutations = {
        "image": valid.replace(image, "other:local"),
        "policy": valid.replace("Never", "Always"),
        "reference": valid.replace(preview.reference, "another"),
        "shape": valid.replace("secretRef", "configMapRef")
        if nested
        else valid.replace("database-url", "wrong"),
        "optional": valid.replace('"secretRef": {', '"secretRef": {"optional": true,')
        if nested
        else valid.replace('"optional": false', '"optional": true'),
        "duplicate": valid + "\n---\n" + valid,
    }
    with CmdMox() as mox:
        mox.mock("helm").returns(stdout=mutations[fault])
        mox.replay()
        with pytest.raises(BindingError, match="Rendered workload refused"):
            asyncio.run(render(preview))


@pytest.mark.parametrize(
    "text", ["bad: [", "a: &a {}\nb: *a", "kind: one\nkind: two", "[" * 100]
)
def test_bad_render(preview: Preview, text: str) -> None:
    """Malformed or ambiguous inputs yield a fixed public refusal."""
    with pytest.raises(BindingError, match="Rendered workload refused") as error:
        verify_manifest(
            text,
            preview.imports.export.name,
            SecretTarget(preview.release.namespace, preview.reference),
            preview.projection,
        )
    assert error.value.__context__ is None, "Parser diagnostic retained"


@pytest.mark.parametrize(
    "extra",
    ['"kind":"Service",', '"bad": &name 1, "other": *name,', '"tagged": !!str value,'],
)
def test_ambiguous_render(preview: Preview, extra: str) -> None:
    """Reject ambiguous YAML even if the remaining Deployment would pass."""
    candidate = "{" + extra + _manifest(preview)[1:]
    with pytest.raises(BindingError, match="Rendered workload refused"):
        verify_manifest(
            candidate,
            preview.imports.export.name,
            SecretTarget(preview.release.namespace, preview.reference),
            preview.projection,
        )


@pytest.mark.parametrize(
    "fault",
    [
        "foreign",
        "substitution",
        "initContainers",
        "ephemeralContainers",
        "Pod",
        "Job",
        "CronJob",
        "DaemonSet",
        "StatefulSet",
        "ReplicaSet",
        "List",
        "custom",
    ],
)
def test_unverified_workload(preview: Preview, fault: str) -> None:
    """Refuse a successful render that leaves a workload outside the checks."""
    doc = json.loads(_manifest(preview))
    doc["metadata"] = {"namespace": preview.release.namespace}
    spec = doc["spec"]["template"]["spec"]
    extra = ""
    if fault == "foreign":
        doc["metadata"]["namespace"] = "elsewhere"
    elif fault == "substitution":
        doc["kind"] = "StatefulSet"
    elif fault.endswith("Containers"):
        spec[fault] = [{"name": "other", "image": "unverified"}]
    else:
        versions = {
            "Job": "batch/v1",
            "CronJob": "batch/v1",
            "Pod": "v1",
            "List": "v1",
            "custom": "example.org/v1",
        }
        extra = "\n---\n" + json.dumps({
            "apiVersion": versions.get(fault, "apps/v1"),
            "kind": "Service" if fault == "custom" else fault,
            "spec": spec,
        })
    with CmdMox() as mox:
        mox.mock("helm").returns(stdout=json.dumps(doc) + extra)
        mox.replay()
        with pytest.raises(BindingError, match="Rendered workload refused"):
            asyncio.run(render(preview))


def _verify_volumes(preview: Preview, volumes: object) -> None:
    """Check the supplied Pod volumes against an otherwise valid Deployment."""
    document = json.loads(_manifest(preview))
    document["spec"]["template"]["spec"]["volumes"] = volumes
    verify_manifest(
        json.dumps(document),
        preview.imports.export.name,
        SecretTarget(preview.release.namespace, preview.reference),
        preview.projection,
    )


@pytest.mark.parametrize("policy", ["Always", "IfNotPresent", "Never"])
def test_image_volume(preview: Preview, policy: str) -> None:
    """An ordinary scratch mount must not hide a second image source."""
    scratch = {"name": "scratch", "emptyDir": {}}
    _verify_volumes(preview, [scratch])
    assets = {
        "name": "assets",
        "image": {"reference": "other.invalid/assets:local", "pullPolicy": policy},
    }
    with pytest.raises(BindingError, match=r"^Rendered workload refused$"):
        _verify_volumes(preview, [scratch, assets])


@pytest.mark.parametrize("volumes", [None, {}, [None], [{"image": None}]])
def test_bad_volumes(preview: Preview, volumes: object) -> None:
    """Map malformed volume collections to the same fixed refusal."""
    with pytest.raises(BindingError, match=r"^Rendered workload refused$"):
        _verify_volumes(preview, volumes)
