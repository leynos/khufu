"""Bound real pipe probes for the source protocol and installed wheel tests."""

import asyncio
import sys


async def run_child(*argv: str, seconds: float = 10) -> tuple[int, str, str]:
    """Run an isolated interpreter on real pipes, for example run_child("-V").

    Returns
    -------
    tuple[int, str, str]
        Exit status, standard output and diagnostics for a fixed test vector.
    """
    child = await asyncio.create_subprocess_exec(
        sys.executable,
        "-I",
        *argv,
        stdin=asyncio.subprocess.DEVNULL,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    try:
        async with asyncio.timeout(seconds):
            out, err = await child.communicate()
    finally:
        if child.returncode is None:
            child.kill()
            await child.wait()
    return await child.wait(), out.decode(), err.decode()
