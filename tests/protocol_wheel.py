"""Verify installed parser bindings from an isolated Python interpreter.

Exercise khufu.cli.protocol with consumer requests, help and invalid input.
Running outside the checkout detects packaging omissions and accidental
dependencies on development tools or the caller's working directory.
"""

import asyncio
import io
import json
import sys
import typing as typ
from pathlib import Path

from khufu.cli import protocol
from khufu.schemas.envelope import Success

if typ.TYPE_CHECKING:
    from khufu.cli.registry import Request


def _binding(request: Request) -> Success:
    """Return only the values bound by the parser.

    Returns
    -------
    Success
        Test observation of the parsed inputs.
    """
    return Success(dict(request.values))


def _verify(name: str) -> None:
    """Check one consumer's parser binding without executing a job.

    Raises
    ------
    RuntimeError
        If the parser changes the result or writes to the wrong stream.
    """
    out = io.StringIO()
    err = io.StringIO()
    args = ["plan", "create", "--app", name, "--suite", "smoke", "--json"]
    status = protocol.invoke(args, _binding, stdout=out, stderr=err)
    expected = {"app": name, "suite": "smoke", "json": True}
    if any((status, err.getvalue())):
        msg = "Consumer invocation failed"
        raise RuntimeError(msg)
    result = json.loads(out.getvalue())["result"]
    if result != expected or result["json"] is not True:
        msg = "Wrong consumer binding"
        raise RuntimeError(msg)
    print(name, "smoke")


async def _child(*argv: str) -> tuple[int, str, str]:
    """Exercise installed dispatch, for example await _child("doctor", "-h").

    Returns
    -------
    tuple[int, str, str]
        Exit status and both captured streams.
    """
    return await run_child(__file__, "--child", *argv)


async def run_child(*argv: str) -> tuple[int, str, str]:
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
        async with asyncio.timeout(10):
            out, err = await child.communicate()
    finally:
        if child.returncode is None:
            child.kill()
            await child.wait()
    return await child.wait(), out.decode(), err.decode()


def _input_error(status: int, out: str, err: str) -> bool:
    """Check the closed-input error independently of the production schema.

    Returns
    -------
    bool
        Whether one safe input diagnostic was the only output.
    """
    invalid_input = 2
    if any((status != invalid_input, out, err.count("\n") != 1, "wheel-canary" in err)):
        return False
    error = json.loads(err)
    if error["status"] != "error" or error["schema_version"] != "1.0":
        return False
    return error["error"]["code"] == "INVALID_ARGUMENTS"


async def _app_help() -> bool:
    """Verify installed help after an Episodic operand.

    Returns
    -------
    bool
        True only for clean output selecting app get.
    """
    status, out, diagnostic = await _child("app", "get", "episodic", "-h")
    if any((status, diagnostic)):
        return False
    return json.loads(out)["result"]["commands"] == ["app get"]


async def _pipes() -> bool:
    """Check that errors and generated help stay on separate channels.

    Returns
    -------
    bool
        True only after all child processes meet their contracts.
    """
    status, out, err = await _child("doctor", "--unknown=wheel-canary")
    if not _input_error(status, out, err):
        return False
    if not await _app_help():
        return False
    status, out, diagnostic = await _child(
        "plan", "create", "--app", "ghillie", "--help"
    )
    if any((status, diagnostic)):
        return False
    if any(("\\u001b" in err + out, "\x1b" in err + out)):
        return False
    help_text = json.loads(out)["result"]["help"]
    return all(("--suite" in help_text, "smoke" in help_text))


def main() -> int:
    """Check package origin, valid inputs and invalid input.

    Returns
    -------
    int
        Zero only after every check passes.
    """
    if not Path(protocol.__file__).is_relative_to(sys.prefix):
        return 1
    if sys.argv[1:2] == ["--child"]:
        return protocol.invoke(
            sys.argv[2:], lambda _: sys.exit(99), stdout=sys.stdout, stderr=sys.stderr
        )
    for name in ("episodic", "ghillie"):
        _verify(name)
    if "espresso" in sys.modules or not asyncio.run(_pipes()):
        return 1
    print("invalid input rejected and generated help verified")
    return 0


if __name__ == "__main__":
    sys.exit(main())
