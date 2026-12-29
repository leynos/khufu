"""Verify installed parser bindings from an isolated Python interpreter.

Exercise khufu.cli.protocol with consumer requests, help and invalid input.
Running outside the checkout detects packaging omissions and accidental
dependencies on development tools or the caller's working directory.
"""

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
from khufu.schemas.envelope import Exit, Failure, Success, encode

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


async def capture(
    *argv: str | Path, env: dict[str, str] | None = None
) -> tuple[int, str, str]:
    """Exercise installed dispatch on real pipes with no available input.

    Returns
    -------
    tuple[int, str, str]
        Exit status, standard output and diagnostics for a fixed test vector.
    """
    child = await asyncio.create_subprocess_exec(
        *argv,
        env=env,
        stdin=asyncio.subprocess.DEVNULL,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    try:
        out, err = await child.communicate()
    finally:
        if child.returncode is None:
            child.kill()
            await child.wait()
    return await child.wait(), out.decode(), err.decode()


async def _child(*argv: str, installed: bool = False) -> tuple[int, str, str]:
    """Run a fresh installed interpreter for one invocation.

    Returns
    -------
    tuple[int, str, str]
        The status, output and diagnostic from the real pipes.
    """
    command = [sys.executable, "-I", __file__, "--child"]
    if installed:
        command = [str(Path(sys.executable).with_name("khufu"))]
    async with asyncio.timeout(10):
        return await capture(*command, *argv)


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


def _fixture(name: str) -> Page | Success | Failure:
    """Supply deterministic operation results solely inside the child probe.

    Returns
    -------
    Page | Success | Failure
        An ordered source, a boundary-sized success or a large conflict.
    """
    if name == "jobs":
        return Page(("job_" + "a" * 64, "job_" + "b" * 64), "jobs-1")
    if name == "apps":
        return Page(("episodic", "ghillie"), "apps-1")
    if name == "report":
        return Page(range(21), "checks-1", key="checks")
    if name == "conflict":
        return Failure(Exit.CONFLICT, "LOST", "x" * 70000)
    empty = encode(Success({"x": ""}), command="doctor", request_id="req_" + "0" * 16)
    return Success({"x": "x" * (int(name) - len(empty.encode()) - 1)})


async def _recover(
    args: list[str], key: str, prefix: list[object], tail: list[object]
) -> bool:
    """Check continuation and terminal state across installed processes.

    Returns
    -------
    bool
        True only if both pages match the expected complete records.
    """
    status, out, err = await _child("--fixture", *args)
    if (status, err) != (0, ""):
        return False
    first = json.loads(out)
    if (first["truncated"], first["result"][key]) != (True, prefix):
        return False
    status, out, err = await _child(
        "--fixture", *args, "--cursor", first["next_cursor"]
    )
    if (status, err) != (0, ""):
        return False
    last = json.loads(out)
    return all((
        last["next_cursor"] is None,
        last["truncated"] is False,
        last["result"][key] == tail,
    ))


async def _boundaries() -> bool:
    """Exercise exact framing and failure classification on real pipes.

    Returns
    -------
    bool
        Whether success and both bounded failures used the expected stream.
    """
    limit = 65536
    status, out, err = await _child("--fixture", str(limit), "doctor")
    if (status, err, len(out.encode())) != (0, "", limit):
        return False
    if not json.loads(out)["result"]["x"]:
        return False
    for name, expected, code in (
        ("65537", 70, "RESPONSE_TOO_LARGE"),
        ("conflict", 5, "LOST"),
    ):
        status, out, err = await _child("--fixture", name, "doctor")
        if (status, out) != (expected, "") or len(err.encode()) > limit:
            return False
        if json.loads(err)["error"]["code"] != code:
            return False
    return True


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


async def _paging() -> bool:
    """Check page reconstruction and wire limits in successive processes.

    Returns
    -------
    bool
        True only if both continuations and all framing cases pass.
    """
    apps = ["apps", "app", "list", "--limit", "1"]
    report = ["report", "report", "get", "report_a"]
    return all((
        await _recover(apps, "items", ["episodic"], ["ghillie"]),
        await _recover(
            ["jobs", "jobs", "list", "--limit", "1"],
            "items",
            ["job_" + "a" * 64],
            ["job_" + "b" * 64],
        ),
        await _recover(report, "checks", list(range(20)), [20]),
        await _boundaries(),
    ))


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
        Whether the bytes and all four command bindings survived packaging.
    """
    if not path.resolve().is_relative_to(sys.prefix):
        return False
    source = Path(__file__).resolve().parents[1] / "khufu/skills/SKILL.md"
    if (raw := path.read_bytes()) != source.read_bytes():
        return False
    app = build_app()
    bindings = []
    for line in raw.decode().splitlines():
        if line.startswith("khufu "):
            request = parse_request(app, shlex.split(line)[1:])
            bindings.append((request.command.path, request.values))
    return bindings == [
        (("agent-context",), {"json": True}),
        (("agent-context",), {"command": "plan create", "detail": True, "json": True}),
        (("plan", "create"), {"app": "episodic", "suite": "smoke", "json": True}),
        (("plan", "create"), {"app": "ghillie", "suite": "smoke", "json": True}),
    ]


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
    if sys.argv[1:3] == ["--child", "--fixture"]:
        return protocol.invoke(
            sys.argv[4:],
            lambda _: _fixture(sys.argv[3]),
            stdout=sys.stdout,
            stderr=sys.stderr,
        )
    if sys.argv[1:2] == ["--child"]:
        return protocol.invoke(
            sys.argv[2:], lambda _: sys.exit(99), stdout=sys.stdout, stderr=sys.stderr
        )
    for name in ("episodic", "ghillie"):
        _verify(name)
    if not asyncio.run(_paging()) or "espresso" in sys.modules:
        return 1
    print("paging and wire boundaries verified")
    if not all((asyncio.run(_context()), asyncio.run(_pipes()))):
        return 1
    print("invalid input rejected and generated help verified")
    return 0


if __name__ == "__main__":
    sys.exit(main())
