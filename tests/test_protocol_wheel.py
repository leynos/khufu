"""Verify the installed protocol in isolated children with closed input."""

import asyncio
import io
import json
import os
import shutil
import tempfile
from pathlib import Path
from unittest import mock

import pytest

from khufu.cli import protocol
from tests import protocol_child
from tests import protocol_wheel as probe


async def _run(*argv: str | Path, target: Path) -> str:
    """Run one checked build or verification command with a private environment.

    Returns
    -------
    str
        Captured standard output, including the probe completion markers.
    """
    async with asyncio.timeout(20):
        status, out, err = await protocol_child.capture(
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


def test_binding_oracle(capsys: pytest.CaptureFixture[str]) -> None:
    """Require independent consumer markers and detect changed parser bindings."""
    for name in ("episodic", "ghillie"):
        probe._verify(name)
    assert capsys.readouterr().out == "episodic smoke\nghillie smoke\n", "Lost consumer"
    with (
        mock.patch.object(probe, "_binding", return_value=probe.Success({})),
        pytest.raises(RuntimeError, match="Wrong consumer binding"),
    ):
        probe._verify("ghillie")
    with pytest.raises(RuntimeError, match="Consumer invocation failed"):
        probe._response(["doctor", "--unknown"], probe._binding)


def _local_response(*argv: str) -> tuple[int, str, str]:
    """Exercise the real parser and encoder with a controllable pipe boundary.

    Returns
    -------
    tuple[int, str, str]
        Exit status and both output channels before fault injection.
    """
    if argv[0] == "--fixture":
        operation = mock.Mock(return_value=probe._fixture(argv[1]))
        argv = argv[2:]
    else:
        operation = mock.Mock(side_effect=pytest.fail)
    out, err = io.StringIO(), io.StringIO()
    status = protocol.invoke(argv, operation, stdout=out, stderr=err)
    return status, out.getvalue(), err.getvalue()


@pytest.mark.parametrize(
    ("target", "fault"),
    [
        ("apps", "first"),
        ("apps", "lost"),
        ("report", "last"),
        ("65536", "extra"),
        ("65537", "channel"),
        ("conflict", "code"),
    ],
)
def test_paging_oracle(target: str, fault: str) -> None:
    """Reject damaged records, oversized streams and misclassified failures."""

    def damaged(*args: str) -> tuple[int, str, str]:
        """Corrupt one selected page or framing response.

        Returns
        -------
        tuple[int, str, str]
            Status and both streams after fault injection.
        """
        status, out, err = _local_response(*args)
        if args[1] != target:
            return status, out, err
        if fault == "lost":
            out = out.replace("ghillie", "episodic")
        if fault == "extra":
            return status, out + " ", err
        if fault == "code":
            return status, out, err.replace("LOST", "OTHER")
        if fault == "channel":
            return status, err, ""
        if fault in {"first", "last"} and ("--cursor" in args) == (fault == "last"):
            return status, out, "unexpected stderr"
        return status, out, err

    with mock.patch.object(probe, "_child", side_effect=_local_response):
        assert asyncio.run(probe._paging()), "Intact replay failed"
    with mock.patch.object(probe, "_child", side_effect=damaged):
        assert not asyncio.run(probe._paging()), "Corruption escaped the probe"


@pytest.mark.parametrize("fault", ["leak", "redirect", "decoration"])
def test_help_oracle(fault: str) -> None:
    """Reject echoed values and help that leaks diagnostics or terminal codes."""

    def damaged(*args: str) -> tuple[int, str, str]:
        """Inject one leak, channel error or escape sequence.

        Returns
        -------
        tuple[int, str, str]
            Status and both streams after fault injection.
        """
        status, out, err = _local_response(*args)
        if status and fault == "leak":
            return status, out, err.replace("Invalid command", "wheel-canary")
        if out and fault == "redirect":
            return status, "", out
        if out and fault == "decoration":
            return status, out.replace("Usage:", "Usage:\\u001b"), err
        return status, out, err

    with mock.patch.object(probe, "_child", side_effect=_local_response):
        assert asyncio.run(probe._pipes()), "Intact help failed"
    with mock.patch.object(probe, "_child", side_effect=damaged):
        assert not asyncio.run(probe._pipes()), "Invalid output escaped the probe"


def _require_protocol_exit(expected: int, reason: str) -> None:
    """Require the probe status, for example zero for a valid page."""
    assert probe.main() == expected, reason


def test_job_page_gate(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Reject a checkout or a repeated job identity across two public pages."""
    repeated = []

    def repeat_job(*args: str) -> tuple[int, str, str]:
        """Simulate a cursor incorrectly returning the previous identity.

        Returns
        -------
        tuple[int, str, str]
            Original response with only the second job changed.
        """
        status, out, err = _local_response(*args)
        if args[1] == "jobs" and "--cursor" in args:
            repeated.append(args[1])
            out = out.replace("job_" + "b" * 64, "job_" + "a" * 64)
        return status, out, err

    monkeypatch.setattr(probe.sys, "prefix", str(tmp_path))
    monkeypatch.setattr(probe.sys, "argv", ["protocol_wheel.py"])
    _require_protocol_exit(1, "Checkout mistaken for an installed package")
    monkeypatch.setattr(protocol, "__file__", str(tmp_path / "protocol.py"))
    with mock.patch.object(probe, "_child", side_effect=repeat_job):
        _require_protocol_exit(1, "Repeated job passed qualification")
    assert repeated == ["jobs"], "Qualification did not reach the second job page"


def test_job_child_channels(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Check page framing and prevent a malformed request reaching the operation."""
    monkeypatch.setattr(probe.sys, "prefix", str(tmp_path))
    monkeypatch.setattr(protocol, "__file__", str(tmp_path / "protocol.py"))
    child = ["protocol_wheel.py", "--child"]
    page = ["--fixture", "jobs", "jobs", "list", "--limit", "1"]
    monkeypatch.setattr(probe.sys, "argv", child + page)
    _require_protocol_exit(0, "Valid job list refused")
    out, err = capsys.readouterr()
    assert not err, "Mixed page channels"
    first = json.loads(out)
    assert first["result"]["items"] == ["job_" + "a" * 64], "Wrong job page"
    assert first["next_cursor"], "Missing continuation"
    invalid = ["jobs", "get", "--unknown=wheel-canary"]
    monkeypatch.setattr(probe.sys, "argv", child + invalid)
    _require_protocol_exit(2, "Invalid selector dispatched")
    out, err = capsys.readouterr()
    assert probe._input_error(2, out, err), "Leaked selector or mixed channels"
