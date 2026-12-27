"""Check the node guards and creation commands with stub commands only.

Compare docs/execplans/roadmap-1.2.1.md with the preview.toml replay verified
by tests/test_episodic_baseline.py. Exercise the temporary write separately
with a simulated close failure. The real pricing catalogue is checked only
by tests/manual/episodic_inputs.py.
"""

import asyncio
import importlib.util
import re
import shlex
import tomllib
from pathlib import Path
from unittest import mock

import pytest
import tomli_w

from tests.test_episodic_baseline import INSTRUCTIONS, RECORD, verify_preview

PLAN = Path(__file__).resolve().parents[1] / "docs/execplans/roadmap-1.2.1.md"


def _check_creation(script: str) -> None:
    """Compare the ExecPlan commands with the validated replay instructions."""
    verify_preview(RECORD)
    record = tomllib.loads(RECORD.read_text(encoding="utf-8"))
    run = record["run"]
    prefix = [
        f"node={record['cluster']['node']}",
        run["pull"],
        *run["verify_node"].splitlines(),
    ]
    lines = script.splitlines()
    assert lines[: len(prefix)] == prefix, "Unsafe creation preconditions"
    creation = run["create"].removeprefix("Pipe cluster.config to ")
    assert lines[len(prefix) :] == creation.splitlines(), "Wrong creation command"


def _creation_block(plan: Path) -> str:
    """Extract the creation recipe.

    Returns
    -------
    str
        The first Bash block in the plan.
    """
    return plan.read_text(encoding="utf-8").split("```bash\n", 1)[1].split("```", 1)[0]


def test_documented_creation_order() -> None:
    """Keep both failure guards ahead of cluster creation in the published recipe."""
    _check_creation(_creation_block(PLAN))


@pytest.mark.parametrize("index", range(6))
@pytest.mark.parametrize("move", [False, True])
def test_broken_creation_block(index: int, *, move: bool) -> None:
    """Every line is required in its original position."""
    lines = _creation_block(PLAN).splitlines()
    command = lines.pop(index)
    if move:
        lines.insert((index + 1) % 6, command)
    with pytest.raises(
        AssertionError, match=r"Unsafe creation preconditions|Wrong creation command"
    ):
        _check_creation("\n".join(lines))


def _install_stubs(directory: Path) -> None:
    """Only these executables can be reached through the child's PATH."""
    scripts = {
        "podman": """
echo "$1" >> trace
if [[ $1 == pull ]]; then
    [[ $MODE != pull ]]
elif [[ $MODE == mismatch ]]; then
    echo wrong
else
    echo "docker.io/kindest/node@${3##*@}"
fi
""",
        "systemd-run": 'shift 6; exec "$@"',
        "kind": 'echo "$1 $2" >> trace',
        "kubectl": "echo unexpected >> trace; exit 99",
    }
    for name, body in scripts.items():
        path = directory / name
        path.write_text("#!/usr/bin/bash\n" + body, encoding="utf-8")
        path.chmod(0o700)
    (directory / "grep").symlink_to("/usr/bin/grep")


async def _run_block(directory: Path, mode: str, script: str) -> int:
    """Execute the validated block against isolated stubs.

    Returns
    -------
    int
        Shell status after the guard or stub creation.
    """
    child = await asyncio.create_subprocess_exec(
        "/usr/bin/bash",
        "--noprofile",
        "--norc",
        "-c",
        script,
        cwd=directory,
        env={"PATH": str(directory), "MODE": mode},
        stdin=asyncio.subprocess.DEVNULL,
    )
    try:
        async with asyncio.timeout(5):
            return await child.wait()
    finally:
        if child.returncode is None:
            child.kill()
            await child.wait()


@pytest.mark.parametrize(
    ("mode", "status", "trace"),
    [
        ("pull", 1, ["pull"]),
        ("mismatch", 1, ["pull", "image"]),
        ("match", 0, ["pull", "image", "create cluster"]),
    ],
)
def test_creation_guards(
    tmp_path: Path, mode: str, status: int, trace: list[str]
) -> None:
    """Only a successful pull and exact digest may reach kind creation."""
    script = _creation_block(PLAN)
    _check_creation(script)
    assert re.fullmatch(
        r"node=docker\.io/kindest/node:v1\.36\.1@sha256:[0-9a-f]{64}",
        script.splitlines()[0],
    ), "Unpinned node"
    assert script.splitlines()[4] == (
        "systemd-run --scope --user -p Delegate=yes env "
        "KIND_EXPERIMENTAL_PROVIDER=podman " + chr(92)
    ), "Unexpected creation wrapper"
    _install_stubs(tmp_path)
    assert asyncio.run(_run_block(tmp_path, mode, script)) == status, (
        "Wrong guard status"
    )
    assert (tmp_path / "trace").read_text(encoding="utf-8").splitlines() == trace, (
        "Unexpected calls"
    )


_LINE_STEPS = ("preflight", "load", "bootstrap", "database", "migrate", "deploy")


def _reject(tmp_path: Path, step: str, replacement: str) -> None:
    """Replace one recipe without changing the order or other evidence."""
    record = tomllib.loads(RECORD.read_text(encoding="utf-8"))
    record["run"][step] = replacement
    path = tmp_path / "preview.toml"
    path.write_text(tomli_w.dumps(record), encoding="utf-8")
    with pytest.raises(AssertionError, match=f"Wrong instructions for {step}"):
        verify_preview(path)


@pytest.mark.parametrize("step", list(INSTRUCTIONS))
def test_missing_instruction(tmp_path: Path, step: str) -> None:
    """Ordered labels without the corresponding instructions are insufficient."""
    _reject(tmp_path, step, "")


@pytest.mark.parametrize("step", list(INSTRUCTIONS))
def test_commented_instruction(tmp_path: Path, step: str) -> None:
    """A marker appearing only in a comment cannot attest to a replay step."""
    recipe = tomllib.loads(RECORD.read_text(encoding="utf-8"))["run"][step]
    _reject(tmp_path, step, "\n".join("# " + line for line in recipe.splitlines()))


@pytest.mark.parametrize("step", _LINE_STEPS)
def test_echoed_instruction(tmp_path: Path, step: str) -> None:
    """Printing a command does not execute it."""
    recipe = tomllib.loads(RECORD.read_text(encoding="utf-8"))["run"][step]
    _reject(tmp_path, step, "echo " + recipe.splitlines()[0])


@pytest.mark.parametrize("step", [*_LINE_STEPS, "create"])
@pytest.mark.parametrize("prefix", ["echo ", "# "])
def test_inactive_marker(tmp_path: Path, step: str, prefix: str) -> None:
    """Keep the original marker as a substring, including within a larger recipe."""
    recipe = tomllib.loads(RECORD.read_text(encoding="utf-8"))["run"][step]
    marker = INSTRUCTIONS[step]
    assert marker in recipe, "Missing control marker"
    _reject(tmp_path, step, recipe.replace(marker, prefix + marker))


def test_disabled_helm_command(tmp_path: Path) -> None:
    """The values continuation cannot prove that Helm ran."""
    recipe = tomllib.loads(RECORD.read_text(encoding="utf-8"))["run"]["deploy"]
    _reject(tmp_path, "deploy", "# " + recipe)


def test_temporary_close_failure(tmp_path: Path) -> None:
    """A buffered write can succeed before close reports a full filesystem."""
    verify_preview(RECORD)
    recipe = tomllib.loads(RECORD.read_text(encoding="utf-8"))["run"]["write"]
    script = tmp_path / "probe.py"
    script.write_text(shlex.split(recipe)[-1], encoding="utf-8")
    spec = importlib.util.spec_from_file_location("temporary_write_probe", script)
    assert spec is not None, "Missing probe module"
    assert spec.loader is not None, "Missing source loader"
    probe = importlib.util.module_from_spec(spec)
    close = mock.Mock(side_effect=OSError("delayed write failure"))
    with mock.patch(
        "tempfile.TemporaryFile", return_value=mock.Mock(close=close)
    ) as temporary:
        with pytest.raises(OSError, match="delayed write failure"):
            spec.loader.exec_module(probe)
        temporary.return_value.write.assert_called_once_with(b"x")


def test_swapped_instructions_are_rejected(tmp_path: Path) -> None:
    """Keep ordered labels intact while swapping their executable recipes."""
    source = RECORD.read_text(encoding="utf-8")
    swapped = (
        source
        .replace("migrate =", "placeholder =")
        .replace("deploy =", "migrate =")
        .replace("placeholder =", "deploy =")
    )
    path = tmp_path / "preview.toml"
    path.write_text(swapped, encoding="utf-8")
    with pytest.raises(AssertionError, match="Wrong instructions for migrate"):
        verify_preview(path)


@pytest.mark.parametrize("step", ["pull", "verify_node"])
@pytest.mark.parametrize("replacement", ["", " || true", " || exit 1 || true"])
def test_failed_node_command_must_stop(
    tmp_path: Path, step: str, replacement: str
) -> None:
    """A missing or masked failure guard must prevent replay."""
    recipe = tomllib.loads(RECORD.read_text(encoding="utf-8"))["run"][step]
    _reject(tmp_path, step, recipe.replace(" || exit 1", replacement))
