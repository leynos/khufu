"""Run the documented node guards with an isolated, stub-only command path."""

import asyncio
import re
from pathlib import Path

import pytest

from tests.test_episodic_baseline import INSTRUCTIONS, _read, _verify_record

PLAN = Path(__file__).resolve().parents[1] / "docs/execplans/roadmap-1.2.1.md"


def _check_creation(script: str) -> None:
    """Compare the ExecPlan commands with the validated replay instructions."""
    record = _read()
    _verify_record(record)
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


_STEPS = list(INSTRUCTIONS)


@pytest.mark.parametrize("step", _STEPS)
def test_missing_instruction(step: str) -> None:
    """Ordered labels without the corresponding instructions are insufficient."""
    record = _read()
    record["run"][step] = ""
    with pytest.raises(AssertionError, match=f"Wrong instructions for {step}"):
        _verify_record(record)


@pytest.mark.parametrize(
    "step",
    ["health", "create_profile", "list", "repeat", "persist", "write", "identify"],
)
def test_commented_instruction(step: str) -> None:
    """A marker appearing only in a comment cannot attest to a replay step."""
    record = _read()
    run = record["run"]
    run[step] = "\n".join("# " + line for line in run[step].splitlines())
    with pytest.raises(AssertionError, match=f"Wrong instructions for {step}"):
        _verify_record(record)
