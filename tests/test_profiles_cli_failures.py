"""Exercise profile CLI normalization and handler refusal boundaries."""

import dataclasses as dc
import typing as typ

import pytest

from khufu.adapters.profiles import FileProfiles
from khufu.application.profiles import Profiles
from khufu.cli.profiles import effective, handle
from khufu.cli.registry import build_app, parse_request
from khufu.domain.profiles import InvalidProfileError
from khufu.schemas.envelope import Success

if typ.TYPE_CHECKING:
    from pathlib import Path


def test_effective_accepts_bounded_numeric_environment(
    tmp_path: Path,
) -> None:
    """Use a valid host numeric preference as an environment layer."""
    request = parse_request(build_app(), ["profile", "get"])
    result = effective(
        request,
        Profiles(FileProfiles(tmp_path)),
        {"KHUFU_CPU": "4"},
    )
    assert result["settings"]["cpu"] == {
        "value": 4,
        "source": "environment",
    }, "Valid environment setting was not resolved"
    assert not list(tmp_path.iterdir()), "Read initialized profile storage"


def test_handle_rejects_unregistered_profile_operation(tmp_path: Path) -> None:
    """A forged parsed request cannot turn an unknown operation into success."""
    request = parse_request(build_app(), ["profile", "create", "local"])
    profiles = Profiles(FileProfiles(tmp_path))
    created = handle(request, profiles, {})
    assert isinstance(created, Success), "Valid operation did not succeed"
    assert created.result == {"profile": "local"}, "Wrong create result"

    unknown_command = dc.replace(request.command, path=("profile", "inspect"))
    unknown_request = dc.replace(request, command=unknown_command)
    with pytest.raises(InvalidProfileError):
        handle(unknown_request, profiles, {})
    assert profiles.names() == ("local",), "Unknown operation changed storage"
