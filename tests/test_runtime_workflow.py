"""Exercise the hosted cold-install step without downloading wheels.

The uv double records each installation and prepares an isolated runner.
Execute the actual generated probe with controlled imports and metadata.
"""

import subprocess  # ruff: ignore[suspicious-subprocess-import] - real Bash integration
import sys
import typing as typ

import pytest
import yaml

from tests.test_runtime_wheels import ROOT

if typ.TYPE_CHECKING:
    from pathlib import Path

INSTALL = r"""
uv() {
    echo "${UV_PYTHON-default} $*" >> installs
    mkdir "$UV_CACHE_DIR" "$UV_PROJECT_ENVIRONMENT"
    mkdir "$UV_PROJECT_ENVIRONMENT/bin"
    cat > "$UV_PROJECT_ENVIRONMENT/bin/python" <<'SH'
#!/bin/bash
echo "${UV_PYTHON-default} ${*:1:$#-1}" >> calls
exec "$INTERPRETER" "${@:1:$#-1}" runner.py "${!#}"
SH
    chmod +x "$UV_PROJECT_ENVIRONMENT/bin/python"
}
"""

RUNNER = """
import importlib.metadata, os, runpy, sys, sysconfig, tomllib, types

branch = os.getenv("UV_PYTHON", "default")
fault = os.environ["FAULT"] if branch == os.environ["TARGET"] else ""
if sys.flags.no_site:
    if fault == "unexpected-pass":
        sys.exit(0)
    if fault == "unrelated":
        raise RuntimeError("unrelated")
elif fault == "missing":
    sys.modules["cyclopts"] = None
else:
    for name in ("cyclopts", "cuprum", "femtologging", "espresso"):
        sys.modules[name] = types.ModuleType(name)
with open("pyproject.toml", "rb") as stream:
    pins = tomllib.load(stream)["project"]["dependencies"]
versions = dict(pin.split("==") for pin in pins)
importlib.metadata.version = lambda n: "wrong" if fault == "version" else versions[n]
sysconfig.get_config_var = lambda key: fault == "gil"
sys.version_info = (3, 13 if fault == "python" else 14)
runpy.run_path(sys.argv[1])
"""

EXPLICIT = "cpython@3.14+gil"


def _run_step(root: Path, target: str, fault: str) -> int:
    """Run the workflow step with a private environment and no inherited tokens.

    Returns
    -------
    int
        Bash exit status after running the cold probe.
    """
    workflow = yaml.safe_load((ROOT / ".github/workflows/ci.yml").read_bytes())
    steps = workflow["jobs"]["lint-test"]["steps"]
    (probe,) = (s for s in steps if s.get("name", "").startswith("Verify the locked"))
    assert probe["shell"] == "bash", "The step needs Bash error handling"
    (root / "runner.py").write_text(RUNNER, encoding="utf-8")
    (root / "pyproject.toml").write_bytes((ROOT / "pyproject.toml").read_bytes())
    script = root / "step.sh"
    script.write_text(INSTALL + probe["run"], encoding="utf-8")
    result = subprocess.run(  # ruff: ignore[subprocess-without-shell-equals-true] - fixed Bash and isolated workflow fixture
        ["/usr/bin/bash", "-eo", "pipefail", str(script)],
        cwd=root,
        env={
            "RUNNER_TEMP": str(root),
            "INTERPRETER": sys.executable,
            "TARGET": target,
            "FAULT": fault,
            "PATH": "/usr/bin:/bin",
        },
        check=False,
        timeout=30,
    )
    return result.returncode


def test_cold_install_branches(tmp_path: Path) -> None:
    """Both fresh environments must run the same isolated validation."""
    assert _run_step(tmp_path, "", "") == 0, "Valid probe failed"
    flags = "sync --locked --no-dev --no-build --no-install-project"
    installs = (tmp_path / "installs").read_text(encoding="utf-8").splitlines()
    assert installs == [f"{EXPLICIT} {flags}", f"default {flags}"], "Missing sync"
    calls = (tmp_path / "calls").read_text(encoding="utf-8").splitlines()
    assert calls == [f"{EXPLICIT} -I -S", f"{EXPLICIT} -I", "default -I"], (
        "Missing validation"
    )


@pytest.mark.parametrize("target", [EXPLICIT, "default"])
@pytest.mark.parametrize("fault", ["version", "python", "gil", "missing"])
def test_bad_install(tmp_path: Path, target: str, fault: str) -> None:
    """Each bad installation must stop the job."""
    assert _run_step(tmp_path, target, fault) != 0, "Invalid runtime accepted"


@pytest.mark.parametrize("fault", ["unexpected-pass", "unrelated"])
def test_site_control(tmp_path: Path, fault: str) -> None:
    """Only the expected missing import qualifies the site-disabled control."""
    assert _run_step(tmp_path, EXPLICIT, fault) != 0, "Invalid control accepted"
