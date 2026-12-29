"""Run an opt-in rootless image workflow against a freshly installed wheel.

Invoke explicitly on a Linux host with local Podman and a systemd user manager.
Unlike the portable suite this gate fails on a missing host prerequisite.
"""

import asyncio
import hashlib
import os
import shutil
import tempfile
import uuid
from pathlib import Path

from tests.manual.image_witness import _require
from tests.protocol_wheel import capture

_ATTEMPTS = 2


async def _install(root: Path) -> Path:
    """Install exactly the candidate and its locked runtime outside the checkout.

    Returns
    -------
    Path
        The isolated interpreter.
    """
    uv = shutil.which("uv") or ""
    _require(uv, "uv required")
    target = root / ".venv"
    python = target / "bin/python"
    env = os.environ | {"UV_PROJECT_ENVIRONMENT": str(target), "UV_OFFLINE": "1"}
    for args in (
        ("build", "--wheel", "--out-dir", root),
        ("sync", "--locked", "--no-dev", "--no-build", "--no-install-project"),
    ):
        status, _, _ = await capture(uv, *args, env=env)
        _require(status == 0, f"Offline uv {args[0]} failed")
    (wheel,) = await asyncio.to_thread(lambda: tuple(root.glob("*.whl")))
    status, _, _ = await capture(
        uv, "pip", "install", "--no-deps", "--python", python, wheel, env=env
    )
    _require(status == 0, "Candidate installation failed")
    print("wheel sha256", hashlib.sha256(wheel.read_bytes()).hexdigest())
    return python


async def _exercise(root: Path) -> None:
    """Run the isolated witness in an observable network-restricted user unit."""
    python = await _install(root)
    script = shutil.copy(Path(__file__).with_name("image_witness.py"), root)
    unit = f"khufu-build-{uuid.uuid4().hex}.service"
    status, output, _ = await capture(
        "systemd-run",
        "--user",
        "--pipe",
        "--wait",
        "--collect",
        f"--unit={unit}",
        f"--working-directory={root}",
        "--setenv=RUSTC_WRAPPER",
        "--setenv=RUSTDOC",
        f"--setenv=PATH={os.environ['PATH']}",
        "-p",
        "RestrictAddressFamilies=AF_UNIX AF_NETLINK",
        "--",
        python,
        "-I",
        script,
        unit,
    )
    _require(status == 0, f"Installed probe failed in {root}")
    _require(output.count("removed verified tag ") == _ATTEMPTS, "Incomplete teardown")
    _require(output.endswith("both attempts verified\n"), "Incomplete installed probe")
    for line in output.splitlines():
        if line.startswith("removed verified tag "):
            print(line)


def test_installed_image_build() -> None:
    """Require two independent builds and all negative controls on a real host."""
    _require(os.geteuid() != 0, "Local rootless Podman required")
    for selector in ("CONTAINER_HOST", "CONTAINER_CONNECTION"):
        _require(not os.getenv(selector), "Remote Podman selector")
    cache = Path.home() / ".cache"
    cache.mkdir(exist_ok=True)
    root = Path(tempfile.mkdtemp(prefix="khufu-image-", dir=cache))
    _require(not root.is_relative_to(Path.cwd()), "Choose an external workspace")
    # Preserve the reservation for investigation if ownership becomes uncertain.
    asyncio.run(_exercise(root))
    shutil.rmtree(root)
    _require(not root.exists(), "Private stage remains")
