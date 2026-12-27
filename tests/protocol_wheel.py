"""Verify installed parser bindings from an isolated Python interpreter."""

import asyncio
import io
import json
import shlex
import sys
import typing as typ
from pathlib import Path

from khufu.cli import protocol
from khufu.cli.registry import build_app, parse_request
from khufu.schemas.bounds import Page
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


def _response(args: list[str], operation: protocol.Operation) -> dict[str, typ.Any]:
    """Decode a successful invocation only when the error channel is empty.

    Returns
    -------
    dict
        The complete response including any continuation.

    Raises
    ------
    RuntimeError
        If either the shell status or the diagnostic stream signals failure.
    """
    out = io.StringIO()
    err = io.StringIO()
    status = protocol.invoke(args, operation, stdout=out, stderr=err)
    if status or err.getvalue():
        msg = "Consumer invocation failed"
        raise RuntimeError(msg)
    return json.loads(out.getvalue())


def _verify(name: str) -> None:
    """Check one consumer's parser binding without executing a job.

    Raises
    ------
    RuntimeError
        If the parser changes the result or writes to the wrong stream.
    """
    args = ["plan", "create", "--app", name, "--suite", "smoke", "--json"]
    expected = {"app": name, "suite": "smoke", "json": True}
    result = _response(args, _binding)["result"]
    if result != expected or result["json"] is not True:
        msg = "Wrong consumer binding"
        raise RuntimeError(msg)
    print(name, "smoke")


async def _child(*argv: str, installed: bool = False) -> tuple[int, str, str]:
    """Exercise installed dispatch on real pipes with no available input.

    Returns
    -------
    tuple[int, str, str]
        Exit status, standard output and diagnostics for a fixed test vector.
    """
    command = [sys.executable, "-I", __file__, "--child"]
    if installed:
        command = [str(Path(sys.executable).with_name("khufu"))]
    child = await asyncio.create_subprocess_exec(
        *command,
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
    if status != invalid_input or out:
        return False
    error = json.loads(err)
    return all((
        err.count("\n") == 1,
        "wheel-canary" not in err,
        error["status"] == "error",
        error["schema_version"] == "1.0",
        error["error"]["code"] == "INVALID_ARGUMENTS",
    ))


def _listing() -> bool:
    """Follow an installed parser continuation.

    Returns
    -------
    bool
        True only after both pages have been decoded in order.
    """
    apps = ("episodic", "ghillie")
    args = ["app", "list", "--limit", "1"]
    listing = Page(apps, "r")
    return _recover(args, listing, list(apps[:1]), list(apps[1:]))


def _recover(
    args: list[str], page: Page, prefix: list[object], tail: list[object]
) -> bool:
    """Check continuation and terminal state through the installed parser.

    Returns
    -------
    bool
        True only if both pages match the expected complete records.
    """
    first = _response(args, lambda _: page)
    if not first["truncated"] or first["result"][page.key] != prefix:
        return False
    last = _response([*args, "--cursor", first["next_cursor"]], lambda _: page)
    return all((
        last["next_cursor"] is None,
        last["truncated"] is False,
        last["result"][page.key] == tail,
    ))


async def _pipes() -> bool:
    """Check that errors and generated help stay on separate channels.

    Returns
    -------
    bool
        True only after both child processes meet their contracts.
    """
    status, out, err = await _child("doctor", "--unknown=wheel-canary")
    if not _input_error(status, out, err):
        return False
    status, out, diagnostic = await _child("plan", "create", "--help")
    if status or diagnostic:
        return False
    if "\\u001b" in err + out or "\x1b" in err + out:
        return False
    help_text = json.loads(out)["result"]["help"]
    return "--suite" in help_text and "smoke" in help_text


async def _result(*args: str) -> dict[str, typ.Any]:
    """Decode a successful installed command with closed stdin.

    Returns
    -------
    dict
        Its single response.

    Raises
    ------
    RuntimeError
        The console rejected a valid invocation or polluted its output.
    """
    status, out, err = await _child(*args, installed=True)
    if any((status, err, out.count("\n") != 1)):
        msg = "Installed invocation failed"
        raise RuntimeError(msg)
    return json.loads(out)["result"]


def _check_skill(path: Path) -> bool:
    """Parse the installed examples after the child exits.

    Returns
    -------
    bool
        Whether both required smoke bindings survived packaging.
    """
    if not path.resolve().is_relative_to(sys.prefix):
        return False
    app = build_app()
    names = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith("khufu "):
            request = parse_request(app, shlex.split(line)[1:])
            if request.values.get("suite") == "smoke":
                names.append(request.values["app"])
    return names == ["episodic", "ghillie"]


async def _context() -> bool:
    """Check the executable's actual metadata handlers and invalid selection.

    Returns
    -------
    bool
        Whether the installed command, index and skill agree.
    """
    invalid_input = 2
    index = await _result("agent-context")
    expanded = await _result("agent-context", "--detail")
    plan = await _result("agent-context", "--command", "plan create")
    skill = await _result("skill-path")
    status, out, err = await _child(
        "agent-context", "--command", "unknown", installed=True
    )
    return all((
        "examples" not in index["commands"][0],
        expanded["commands"][0]["examples"],
        [entry["name"] for entry in plan["commands"]] == ["plan create"],
        _check_skill(Path(skill["path"])),
        status == invalid_input,
        not out,
        err.count("\n") == 1,
        json.loads(err)["error"]["code"] == "INVALID_SELECTION",
    ))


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
    if not _listing() or "espresso" in sys.modules:
        return 1
    report = Page(range(21), "checks-1", key="checks")
    if not _recover(["report", "get", "report_a"], report, list(range(20)), [20]):
        return 1
    print("listing and report continuations verified")
    if not all((asyncio.run(_context()), asyncio.run(_pipes()))):
        return 1
    print("invalid input rejected and generated help verified")
    return 0


if __name__ == "__main__":
    sys.exit(main())
