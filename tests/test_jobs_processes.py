"""Process-level observer controls with a deterministic manager boundary.

Use a separate ledger connection for the worker and fresh Python interpreters
for observers. This checks races in the same barrier as the installed witness
without requiring systemd in the ordinary test environment.
"""

import asyncio
import os
import sys
from concurrent import futures
from pathlib import Path
from unittest import mock

import pytest

from khufu.adapters.ledger import ledger
from khufu.application.supervision import claim, finalize
from khufu.domain.submission import Manager
from khufu.domain.supervision import Accepted, Attempt, Observation, Stop
from tests import test_jobs_barrier as barrier
from tests import test_jobs_wheel as witness
from tests.service_fixture import ABSENT_SERVICE, active_service
from tests.test_jobs_wheel import main as qualify_wheel
from tests.test_supervision_wheel import _wait

_INVOCATION = "e" * 32
_ACTIVE = active_service(_INVOCATION)


_SECOND = "0123456789abcdef" * 2
_COMPETING = active_service(_SECOND)


def _contender(directory: Path, attempt: Attempt) -> None:
    """Run the production entry with the manager claim supplied by this fixture."""
    from khufu import worker as production

    with ledger(directory) as store:
        job = attempt.job
        _wait(lambda: getattr(store.worker(job), "invocation", None))
        assert claim(store, attempt, _SECOND, _COMPETING), "Claim refused"
        args = ["worker", "run", str(directory), job.value.hex(), "1"]
        with (
            mock.patch.object(production, "enter", return_value=True),
            mock.patch.object(production, "sys", argv=args),
            mock.patch.object(production, "os", environ={"INVOCATION_ID": _SECOND}),
        ):
            status = production.main(timeout=0.1)
        result = Stop("exit-code", str(status), "d" * 32)
        assert finalize(store, attempt, _SECOND, result), "No contender receipt"


def _worker(directory: Path, attempt: Attempt) -> None:
    """Hold the real mutation window until the observer releases the service."""
    with ledger(directory) as store:
        job = attempt.job
        _wait(lambda: getattr(store.worker(job), "invocation", None))
        args = ["worker", "run", str(directory), job.value.hex(), "1"]
        with (
            mock.patch.object(
                barrier,
                "enter",
                side_effect=lambda: claim(store, attempt, _INVOCATION, _ACTIVE),
            ),
            mock.patch.object(barrier, "sys", argv=args),
        ):
            barrier.run()
        assert finalize(store, attempt, _INVOCATION, Stop("success", "0", "c" * 32)), (
            "Stop failed"
        )


@pytest.fixture
def qualification_root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Supply a private installation boundary for qualification harness tests.

    Returns
    -------
    Path
        Root under which the witness must allocate private state.
    """
    for variable in ("XDG_CONFIG_HOME", "XDG_STATE_HOME"):
        monkeypatch.setenv(variable, str(tmp_path))
    monkeypatch.setattr(witness.khufu, "__file__", str(tmp_path / "package.py"))
    monkeypatch.setattr(witness.sys, "prefix", str(tmp_path))
    monkeypatch.setattr(witness.sys, "argv", ["qualification", str(tmp_path)])
    return tmp_path


def test_observers_end_independently(
    qualification_root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Require both real process exits while the authenticated worker lives."""
    for key in tuple(os.environ):
        if key.startswith("KHUFU_"):
            monkeypatch.delenv(key)
    launch = asyncio.create_subprocess_exec
    active: dict[Attempt, futures.Future[None]] = {}

    def start(attempt: Attempt) -> Accepted:
        """Return a receipt after scheduling an independently connected worker.

        Returns
        -------
        Accepted
            The manager identity that the worker must observe.
        """
        assert attempt not in active, "Unexpected redispatch"
        service = _contender if active else _worker
        active[attempt] = pool.submit(
            service, Path(os.environ["XDG_STATE_HOME"]) / "khufu", attempt
        )
        return Accepted(_SECOND if service is _contender else _INVOCATION)

    def inspect(attempt: Attempt) -> Observation:
        """Report collection only when the worker future has completed.

        Returns
        -------
        Observation
            The selected attempt's current service state.
        """
        if active[attempt].done():
            return ABSENT_SERVICE
        return _ACTIVE if attempt == next(iter(active)) else _COMPETING

    async def console(
        binary: str, *args: str, stdout: int, stderr: int
    ) -> asyncio.subprocess.Process:
        """Execute the same console entry in a clean Python interpreter.

        Returns
        -------
        asyncio.subprocess.Process
            The child process owned by this test.
        """
        assert binary.endswith("/khufu"), "Unexpected executable"
        script = """
from unittest.mock import patch
from khufu.adapters.commands.supervision import UserServices
from khufu.console import main
from khufu.domain.supervision import Activity, Load, Outcome, Observation

gone = Observation(Load.ABSENT, Activity.IDLE, Outcome.SUCCESS, "")
with patch.object(UserServices, "inspect", return_value=gone):
    raise SystemExit(main())
"""
        return await launch(
            sys.executable, "-c", script, *args, stdout=stdout, stderr=stderr
        )

    with (
        futures.ThreadPoolExecutor(max_workers=2) as pool,
        mock.patch.object(
            witness.UserServices,
            "probe",
            side_effect=lambda env: Manager(env, os.getuid()),
        ),
        mock.patch.object(witness.UserServices, "start", side_effect=start),
        mock.patch.object(witness.UserServices, "inspect", side_effect=inspect),
        mock.patch.object(asyncio, "create_subprocess_exec", side_effect=console),
    ):
        qualify_wheel()
        for service in active.values():
            service.result(timeout=2)
    assert not any(qualification_root.iterdir()), "Private state survived success"


def test_witness_cleanup_on_failure(
    qualification_root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A failed qualification must remove only its own temporary state."""
    owned = []

    def abort(path: Path) -> None:
        """Leave one witness artefact, then fail before starting a service.

        Raises
        ------
        TimeoutError
            Deliberately fail the witness.
        """
        assert path.parent == qualification_root, "Escaped caller-owned lease"
        (path / "sentinel").touch()
        owned.append(path)
        message = "simulated qualification failure"
        raise TimeoutError(message)

    sentinel = qualification_root / "outside"
    sentinel.touch()
    monkeypatch.setattr(witness, "witness", abort)
    with pytest.raises(TimeoutError) as failure:
        qualify_wheel()
    assert failure.value.args == ("simulated qualification failure",), "Wrong error"
    assert len(owned) == 1, "Witness did not reach qualification"
    assert tuple(qualification_root.iterdir()) == (sentinel,), "Lease contents changed"


def test_unconnected_observer_is_reaped(qualification_root: Path) -> None:
    """A failed connection check must reap even a still-running observer."""

    async def fail_connection() -> None:
        """Launch a bounded stand-in that cannot connect to the ledger."""
        child = await asyncio.create_subprocess_exec(
            sys.executable, "-c", "import time; time.sleep(15)", cwd=qualification_root
        )
        try:
            with (
                mock.patch.object(
                    asyncio, "create_subprocess_exec", return_value=child
                ),
                mock.patch.object(witness, "_connected", side_effect=TimeoutError),
                pytest.raises(TimeoutError),
            ):
                await witness._command(130, "jobs", "get", "unreachable", "--wait")
            assert child.returncode is not None, "Observer leaked"
            assert child.returncode < 0, "Observer exited without receiving a signal"
        finally:
            if child.returncode is None:
                child.kill()
                await child.wait()

    asyncio.run(fail_connection())
