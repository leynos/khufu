"""Verify the installed protocol in isolated children with closed input."""

import asyncio
import os
import shutil
import tempfile
from pathlib import Path

from tests.protocol_wheel import capture


async def _run(*argv: str | Path, target: Path) -> str:
    """Run one checked build or verification command with a private environment.

    Returns
    -------
    str
        Captured standard output, including the probe completion markers.
    """
    async with asyncio.timeout(20):
        status, out, err = await capture(
            *argv, env=os.environ | {"UV_PROJECT_ENVIRONMENT": str(target)}
        )
    assert status == 0, f"{argv[1]} exited with {status}"
    if argv[1] == "-I":
        assert not err, "Unexpected diagnostic from installed probe"
    return out


async def _install_and_probe(root: Path) -> None:
    """Exercise a fresh installed wheel and its locked runtime dependencies."""
    uv = shutil.which("uv")
    assert uv, "The installed candidate requires uv"
    target = root / ".venv"
    python = target / "bin/python"
    await _run(uv, "build", "--wheel", "--out-dir", root, target=target)
    await _run(
        uv,
        "sync",
        "--locked",
        "--no-dev",
        "--no-build",
        "--no-install-project",
        target=target,
    )
    (wheel,) = await asyncio.to_thread(lambda: tuple(root.glob("*.whl")))
    await _run(
        uv, "pip", "install", "--no-deps", "--python", python, wheel, target=target
    )
    output = await _run(python, "-I", "tests/protocol_wheel.py", target=target)
    assert "paging and wire boundaries verified" in output, "Missing probe"


def test_installed_protocol() -> None:
    """Check installed parser bindings and all child process contracts."""
    Path("build").mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir="build") as directory:
        asyncio.run(_install_and_probe(Path(directory).resolve()))
