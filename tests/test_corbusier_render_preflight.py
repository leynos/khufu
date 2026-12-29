"""Exercise the Corbusier Make preflight without a consumer checkout.

Run the real guards and archive extraction against a disposable Git tree.
The recorder checks Helm arguments and the pipe reader checks the archive. The separate
test-corbusier-render gate still requires the pinned repository and Helm.
"""

import asyncio
import os
import shutil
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
            "PATH": os.pathsep.join((str(root), os.environ.get("PATH", os.defpath))),
            "GIT_CONFIG_NOSYSTEM": "1",
        },
        stdin=asyncio.subprocess.DEVNULL,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    out, err = await child.communicate()
    return await child.wait(), out.decode(), err.decode()


def _git(root: Path, *args: str) -> str:
    """Prepare a chart tree without a remote or user configuration.

    Returns
    -------
    str
        Git output, for example the tree ID from write-tree.
    """
    status, out, err = asyncio.run(_run(root, "git", *args))
    assert status == 0, err
    return out.strip()


def _commit(root: Path) -> str:
    """Commit a chart snapshot with a local synthetic identity.

    Returns
    -------
    str
        Revision to pin or use as a replacement.
    """
    _git(root, "add", "charts")
    tree = _git(root, "write-tree")
    return _git(
        root,
        "-c",
        "user.name=Fixture",
        "-c",
        "user.email=test@example.invalid",
        "commit-tree",
        tree,
        "-m",
        "chart",
    )


def _prepare(root: Path, *, wrong_tree: bool) -> None:
    """Pin only the temporary Makefile to the fixture and install recorders."""
    chart = root / "charts" / "corbusier"
    chart.mkdir(parents=True)
    values = chart / "values.local.yaml"
    values.write_text("pinned\n", encoding="utf-8")
    _git(root, "init", "--quiet")
    revision = _commit(root)
    tree = _git(root, "rev-parse", f"{revision}:charts/corbusier")
    values.write_text("uncommitted\n", encoding="utf-8")
    _git(root, "replace", revision, _commit(root))
    assert _git(root, "rev-parse", f"{revision}:charts/corbusier") != tree, (
        "Replacement must redirect the chart before Make disables it"
    )
    recipe = _MAKEFILE.read_text(encoding="utf-8")
    recipe = recipe.replace(_SOURCE["render_revision"], revision)
    recipe = recipe.replace(_SOURCE["chart_tree"], revision if wrong_tree else tree)
    (root / "Makefile").write_text(recipe, encoding="utf-8")
    helm = root / "helm"
    helm.write_text(
        '#!/bin/sh\nprintf "%s\\n" "$@" > invoked\ncat "$3/values.local.yaml"\n',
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


def test_reach_helm_with_pinned_tree(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Require the probe to see archived values instead of working edits."""
    _prepare(tmp_path, wrong_tree=False)
    tools = tmp_path / "caller-bin"
    tools.mkdir()
    tar = shutil.which("tar")
    assert tar is not None, "Missing tar prerequisite"
    (tools / "real-tar").symlink_to(tar)
    wrapper = tools / "tar"
    wrapper.write_text(
        '#!/bin/sh\ntouch extracted\nexec real-tar "$@"\n', encoding="utf-8"
    )
    wrapper.chmod(0o700)
    monkeypatch.setenv("PATH", str(tools), prepend=os.pathsep)
    status, _, err = _make(tmp_path, str(tmp_path))
    assert status == 0, err
    assert (tmp_path / "extracted").exists(), "Caller tool path discarded"
    invocation = (tmp_path / "invoked").read_text(encoding="utf-8")
    arguments = invocation.splitlines()
    chart = arguments[2]
    assert Path(chart).parent == Path("build"), "Wrong archive directory"
    assert arguments[:3] == ["template", "corbusier", chart], "Wrong Helm target"
    assert arguments[3:7] == [
        "--namespace",
        "corbusier",
        "--values",
        str(Path(chart) / "values.local.yaml"),
    ], "Wrong local values or namespace"
    assert arguments[7:] == [
        "--set",
        "existingSecretName=probe-name",
        "--set",
        "image.repository=corbusier",
        "--set",
        "image.tag=local",
    ], "Wrong Helm arguments"
    received = (tmp_path / "received").read_text(encoding="utf-8")
    assert received == "pinned\n", "Chart archive bypassed"


def test_propagate_helm_failure(tmp_path: Path) -> None:
    """A successful pipe reader cannot hide a failing render."""
    _prepare(tmp_path, wrong_tree=False)
    helm = tmp_path / "helm"
    helm.write_text(
        "#!/bin/sh\necho partial\necho failed-render >&2\nexit 17\n", encoding="utf-8"
    )
    status, _, err = _make(tmp_path, str(tmp_path))
    assert "failed-render" in err, "Helm was not reached"
    assert (tmp_path / "received").read_text(encoding="utf-8") == "partial\n", (
        "Reader did not consume the partial render"
    )
    assert status != 0, "Helm failure hidden by the reader"
