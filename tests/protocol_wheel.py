"""Verify installed parser bindings from an isolated Python interpreter."""

import io
import json
import sys
import typing as typ
from pathlib import Path

from khufu.cli import protocol
from khufu.schemas.envelope import Exit, Success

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
    if status or err.getvalue():
        msg = "Consumer invocation failed"
        raise RuntimeError(msg)
    if json.loads(out.getvalue())["result"] != expected:
        msg = "Wrong consumer binding"
        raise RuntimeError(msg)
    print(name, "smoke")


def main() -> int:
    """Check package origin, valid inputs and invalid input.

    Returns
    -------
    int
        Zero only after every check passes.
    """
    if not Path(protocol.__file__).is_relative_to(sys.prefix):
        return 1
    for name in ("episodic", "ghillie"):
        _verify(name)
    if "espresso" in sys.modules:
        return 1
    out = io.StringIO()
    err = io.StringIO()
    status = protocol.invoke(["doctor", "--unknown"], _binding, stdout=out, stderr=err)
    if status != Exit.INVALID_INPUT or out.getvalue():
        return 1
    if json.loads(err.getvalue())["error"]["code"] != "INVALID_ARGUMENTS":
        return 1
    print("invalid input rejected")
    return 0


if __name__ == "__main__":
    sys.exit(main())
