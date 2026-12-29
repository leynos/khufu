"""Verify doctor admission against Cuprum's actual inherited environment.

Exercise console dispatch with warm metadata and private version stubs. Marker
files identify every launch without putting environment values in diagnostics.
"""

import functools
import io
import json
import os
import typing as typ
from unittest import mock

import pytest

from khufu import console
from khufu.adapters import doctor
from khufu.adapters.commands import host
from khufu.cli.protocol import invoke

if typ.TYPE_CHECKING:
    from pathlib import Path

    import cuprum

    from khufu.domain.preflight import Readings


def _tools(root: Path) -> None:
    """Install two isolated version probes with observable launch markers."""
    root.mkdir()
    for name, version in (("podman", "podman version 5.4.0"), ("kind", "kind v0.29.0")):
        stub = root / name
        stub.write_text(
            '#!/bin/sh\n: > "$0.started"\n' + f"echo '{version}'\n",
            encoding="ascii",
        )
        stub.chmod(0o700)


@pytest.mark.parametrize(
    ("case", "expected"),
    [
        ("aligned", {"podman.started", "kind.started"}),
        ("PATH", set()),
        ("CONTAINER_HOST", set()),
        ("CONTAINERS_STORAGE_CONF", set()),
        ("collection", set()),
        ("between", {"podman.started"}),
    ],
)
def test_inherited_environment(tmp_path: Path, case: str, expected: set[str]) -> None:
    """Require the admitted mapping to stay valid throughout the warm run."""
    selected = tmp_path / "selected"
    ambient = tmp_path / "private-canary"
    _tools(selected)
    _tools(ambient)
    env = {
        "PATH": str(selected),
        "HOME": str(tmp_path),
        "XDG_RUNTIME_DIR": str(tmp_path),
    }
    inherited = env | ({case: str(ambient)} if case.isupper() else {})
    observe = host._observe

    async def probe(command: cuprum.SafeCmd) -> Readings:
        """Change the selector after the first real observation.

        Returns
        -------
        Readings
            The observed stub version.
        """
        result = await observe(command)
        if case == "between":
            os.environ["CONTAINER_HOST"] = "private-canary"
        return result

    def warm(*_args: object) -> bool:
        """Model a change while metadata is being read.

        Returns
        -------
        bool
            Whether the controlled store is active.
        """
        if case == "collection":
            os.environ["CONTAINERS_STORAGE_CONF"] = "private-canary"
        return True

    out, err = io.StringIO(), io.StringIO()
    with (
        mock.patch.dict(os.environ, inherited, clear=True),
        mock.patch.object(doctor, "_ROOTS", ()),
        mock.patch.object(doctor, "local", return_value={"XDG_RUNTIME": True}),
        mock.patch.object(doctor.host_session, "existing_session", return_value=set()),
        mock.patch.object(doctor, "active_store", side_effect=warm),
        mock.patch.object(
            doctor.host_engine, "observe", return_value={"STORAGE": True}
        ),
        mock.patch.object(host, "_observe", probe),
    ):
        dispatch = functools.partial(
            console.dispatch, env=env if case.isupper() else os.environ
        )
        status = invoke(["doctor"], dispatch, stdout=out, stderr=err)
    assert not list(ambient.glob("*.started")), "Ambient executable ran"
    assert {p.name for p in selected.glob("*.started")} == expected, "Wrong probes"
    assert status == 3, "Incomplete host reported success"
    assert not out.getvalue(), "Unexpected success output"
    assert "private-canary" not in err.getvalue(), "Refusal disclosed private settings"
    message = json.loads(err.getvalue())["error"]["message"]
    if case == "aligned":
        assert "PODMAN_VERSION_OBSERVED" in message, "Lost the selected observation"
    else:
        assert "KIND_VERSION_UNAVAILABLE" in message, "Missing drift refusal"


def test_remote_configuration(tmp_path: Path) -> None:
    """Configured connections are rejected even without a remote environment."""
    config = tmp_path / "containers"
    config.mkdir()
    (config / "containers.conf").write_text(
        '[engine]\nactive_service="remote"\n', encoding="utf-8"
    )
    remote = doctor.local_engine(tmp_path, {"XDG_CONFIG_HOME": str(tmp_path)}, ())
    assert remote is False, "Configured remote connection accepted"
