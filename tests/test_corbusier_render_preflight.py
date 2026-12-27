"""Exercise the Corbusier Make preflight without a consumer checkout.

Run the real guards and archive extraction against a disposable Git tree.
The Helm recorder and pipe reader prove reachability only. The separate
test-corbusier-render gate still requires the pinned repository and Helm.
"""

import asyncio
import os
import tomllib
from pathlib import Path

import pytest

from tests.test_corbusier_baseline import RECORD

_MAKEFILE = Path(__file__).parents[1] / "Makefile"
_SOURCE = tomllib.loads(RECORD.read_text(encoding="utf-8"))["source"]


async def _run(root: Path, *argv: str) -> tuple[int, str, str]:
    """Run a local test command with isolated Git settings and tool lookup.

    Returns
    -------
    tuple[int, str, str]
        Exit status and separate output streams.
    """
    child = await asyncio.create_subprocess_exec(
        *argv,
        cwd=root,
        env={
            "HOME": str(root),
            "LC_ALL": "C",
            "PATH": os.pathsep.join((str(root), os.defpath)),
            "GIT_CONFIG_NOSYSTEM": "1",
        },
        stdin=asyncio.subprocess.DEVNULL,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    out, err = await child.communicate()
    return await child.wait(), out.decode(), err.decode()


def _git(root: Path, *args: str) -> str:
    """Prepare a chart tree without a remote, author identity or commit.

    Returns
    -------
    str
        Git output, for example the tree ID from write-tree.
    """
    status, out, err = asyncio.run(_run(root, "git", *args))
    assert status == 0, err
    return out.strip()


def _prepare(root: Path, *, wrong_tree: bool) -> None:
    """Pin only the temporary Makefile to the fixture and install recorders."""
    chart = root / "charts" / "corbusier"
    chart.mkdir(parents=True)
    values = chart / "values.local.yaml"
    values.write_text("pinned\n", encoding="utf-8")
    _git(root, "init", "--quiet")
    _git(root, "add", "charts")
    revision = _git(root, "write-tree")
    tree = _git(root, "rev-parse", f"{revision}:charts/corbusier")
    values.write_text("uncommitted\n", encoding="utf-8")
    recipe = _MAKEFILE.read_text(encoding="utf-8")
    recipe = recipe.replace(_SOURCE["render_revision"], revision)
    recipe = recipe.replace(_SOURCE["chart_tree"], revision if wrong_tree else tree)
    (root / "Makefile").write_text(recipe, encoding="utf-8")
    helm = root / "helm"
    helm.write_text(
        '#!/bin/sh\necho "$1 $2" > invoked\ncat "$3/values.local.yaml"\n',
        encoding="utf-8",
    )
    helm.chmod(0o700)
    reader = root / ".venv" / "bin" / "python"
    reader.parent.mkdir(parents=True)
    reader.write_text("#!/bin/sh\ncat > received\n", encoding="utf-8")
    reader.chmod(0o700)


def _make(root: Path, repo: str) -> tuple[int, str, str]:
    """Run the pinned target with a controlled repository path.

    Returns
    -------
    tuple[int, str, str]
        Make status and both output channels.
    """
    args = ("make", "-f", "Makefile", "test-corbusier-render", f"CORBUSIER_REPO={repo}")
    return asyncio.run(_run(root, *args))


@pytest.mark.parametrize(
    ("case", "diagnostic"),
    [
        ("empty", "Set CORBUSIER_REPO to a local Corbusier repository"),
        ("relative", "Expected absolute CORBUSIER_REPO"),
        ("absent", "cannot change to"),
        ("mismatch", "Wrong chart tree"),
    ],
)
def test_reject_before_helm(tmp_path: Path, case: str, diagnostic: str) -> None:
    """Require each specific refusal before a renderer can run."""
    _prepare(tmp_path, wrong_tree=case == "mismatch")
    repos = {"empty": "", "relative": ".", "absent": str(tmp_path / "absent")}
    status, _, err = _make(tmp_path, repos.get(case, str(tmp_path)))
    assert status != 0, "Invalid repository accepted"
    assert diagnostic in err, "Wrong preflight failure"
    assert not (tmp_path / "invoked").exists(), "Premature render"
    assert not (tmp_path / "build").exists(), "Preflight reached archive setup"


def test_reach_helm_with_pinned_tree(tmp_path: Path) -> None:
    """Require the probe to see archived values instead of working edits."""
    _prepare(tmp_path, wrong_tree=False)
    status, _, err = _make(tmp_path, str(tmp_path))
    assert status == 0, err
    invocation = (tmp_path / "invoked").read_text(encoding="utf-8")
    assert invocation == "template corbusier\n", "Wrong Helm operation"
    received = (tmp_path / "received").read_text(encoding="utf-8")
    assert received == "pinned\n", "Chart archive bypassed"
