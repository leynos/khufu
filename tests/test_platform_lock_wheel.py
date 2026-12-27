"""Verify the absent release lock and test-only resource in an installed wheel.

The environment is disposable. Only the test resource is added after checking
the unmodified distribution. It must never qualify the ordinary loader.
"""

import hashlib
import shutil
import typing as typ

import pytest

from tests.test_installed_context import installed_python
from tests.test_package_boundaries import ROOT, _builder, _require_success
from tests.test_platform_lock import SAMPLE

if typ.TYPE_CHECKING:
    from pathlib import Path


@pytest.mark.timeout(90)
def test_installed_lock(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Check both release refusal and isolated parsing outside the checkout."""
    probe = tmp_path / "probe.py"
    shutil.copyfile(ROOT / "tests/platform_lock_probe.py", probe)
    sample = tmp_path / "unqualified.toml"
    shutil.copyfile(SAMPLE, sample)
    digest = hashlib.sha256(sample.read_bytes()).hexdigest()
    with installed_python(monkeypatch) as python:
        command = _builder(str(python))("-I", str(probe), digest)
        _require_success(command, tmp_path)
