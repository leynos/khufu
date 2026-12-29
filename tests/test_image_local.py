"""Enforce live local-engine checks at both Podman dispatch boundaries."""

import typing as typ
from unittest import mock

import cuprum
import pytest

from khufu.adapters.commands import images
from khufu.adapters.frozen import freeze
from khufu.domain.images import Inputs

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    from pathlib import Path

    from khufu.adapters.frozen import Frozen


@pytest.fixture
def frozen(tmp_path: Path) -> Frozen:
    """Stage an input outside its source tree.

    Returns
    -------
    Frozen
        A verified input with no prior build.
    """
    root = tmp_path / "source"
    root.mkdir()
    (root / "Dockerfile").write_bytes(b"FROM scratch\n")
    return freeze(root, tmp_path, Inputs("linux/amd64", "Dockerfile"))


@pytest.fixture
def podman(monkeypatch: pytest.MonkeyPatch) -> mock.Mock:
    """Intercept both command boundaries before any real engine access.

    Returns
    -------
    mock.Mock
        One call history for the build and any subsequent inspection.
    """
    command = mock.Mock()
    command.return_value.exit_code = 0
    monkeypatch.setattr(cuprum.SafeCmd, "run_sync", command)
    return command


def _require_refusal(operation: cabc.Callable[[], str]) -> None:
    """Require the precise engine policy refusal."""
    with pytest.raises(ValueError, match=r"^Local rootless Podman required$"):
        operation()


@pytest.mark.parametrize("uid", [0, 1000])
def test_remote_build(
    frozen: Frozen, tmp_path: Path, uid: int, podman: mock.Mock
) -> None:
    """A rootful process or inherited override blocks both commands."""
    observation = images.LocalEngine(uid, remote=uid != 0)
    identity = tmp_path / "iid"
    identity.write_bytes(b"a" * 64)
    with (
        mock.patch.object(
            images, "sample_local_engine", return_value=observation
        ) as sample,
    ):
        _require_refusal(frozen.build)
        _require_refusal(lambda: images.verify_identity(frozen.plan, identity))
    assert sample.call_count == 2, "Reused a stale process observation"
    podman.assert_not_called()


@pytest.mark.parametrize("setting", ["CONTAINER_HOST", "CONTAINER_CONNECTION"])
def test_changed_connection(
    frozen: Frozen, monkeypatch: pytest.MonkeyPatch, setting: str, podman: mock.Mock
) -> None:
    """An override introduced after a local build must block inspection."""
    for key in ("CONTAINER_HOST", "CONTAINER_CONNECTION"):
        monkeypatch.delenv(key, raising=False)

    def redirect(*, capture: bool = True) -> mock.Mock:
        """Simulate a successful build before a remote override is introduced.

        Returns
        -------
        mock.Mock
            A zero exit status for the build only.
        """
        assert podman.call_count == 1, "Inspection reached redirected engine"
        assert not capture, "Captured build output"
        (frozen.stage.parent / "iid").write_bytes(b"a" * 64)
        monkeypatch.setenv(setting, "remote")
        return podman.return_value

    podman.configure_mock(side_effect=redirect)
    _require_refusal(frozen.build)
    podman.assert_called_once_with(capture=False)
