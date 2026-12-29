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
    )


@pytest.mark.parametrize("status", [0, 1])
def test_render(
    preview: Preview, status: int, capsys: pytest.CaptureFixture[str]
) -> None:
    """Capture a real shim invocation and verify temporary file lifetime."""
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
        return "manifest", canary, status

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
            assert actual == Digest.of(b"manifest"), "Wrong render"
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
    options = {
        "flux": dc.replace(preview, live=dc.replace(_SEEN, flux_absent=False)),
        "unknown": dc.replace(preview, record=None),
        "foreign": dc.replace(preview, executor=Digest.of(b"foreign")),
        "stale": dc.replace(preview, current=()),
        "name": dc.replace(preview, reference="--option"),
        "escape": dc.replace(preview, chart=dc.replace(preview.chart, path="../chart")),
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
