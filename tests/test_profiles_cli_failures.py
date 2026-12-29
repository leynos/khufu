"""Exercise profile CLI normalization and handler refusal boundaries.

Exercise profile dispatch and the protocol observer together to check
that private storage diagnostics cannot replace the public failure.
"""

import dataclasses as dc
import functools
import io
import json
import secrets
import sys
from pathlib import Path
from unittest import mock

import pytest

from khufu import console
from khufu.adapters.profiles import FileProfiles
from khufu.application.profiles import Profiles
from khufu.cli.profiles import effective, handle
from khufu.cli.protocol import Invocation, invoke
from khufu.cli.registry import build_app, parse_request
from khufu.domain.profiles import InvalidProfileError
from khufu.ports.profiles import IndeterminateWriteError, UnsafeStorageError
from khufu.schemas.envelope import Success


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


def test_dispatch_binds_independent_environment(tmp_path: Path) -> None:
    """Use two private selections with the same parsed request."""
    request = parse_request(build_app(), ["profile", "get"])
    env = {"XDG_CONFIG_HOME": str(tmp_path), "KHUFU_CPU": "3"}
    first = console.dispatch(request, env=env)
    second = console.dispatch(request, env={**env, "KHUFU_CPU": "4"})
    assert isinstance(first, Success), "First read failed"
    assert isinstance(second, Success), "Second read failed"
    assert first.result != second.result, "Dispatch ignored environment"
    assert not list(tmp_path.iterdir()), "Read created storage"


def test_account_home_fallback(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A missing HOME uses the account home only at console composition."""
    root = tmp_path / ".config"
    Profiles(FileProfiles(root)).create("local", {"cpu": 2})
    with (
        mock.patch.object(console, "os", environ={}),
        mock.patch.object(Path, "home", return_value=tmp_path),
        mock.patch.object(sys, "argv", ["khufu", "profile", "get", "local", "--json"]),
    ):
        status = console.main()
    out, err = capsys.readouterr()
    assert status == 0, "Account profile inaccessible"
    assert not err, "Account fallback emitted diagnostics"
    assert json.loads(out)["result"]["profile"] == "local", "Read another home"


@pytest.mark.parametrize(
    ("fault", "private", "diagnostic"),
    [
        (UnsafeStorageError, "PROFILE_UNSAFE", ("PROFILE_STORAGE", 6)),
        (OSError, "PROFILE_IO", ("PROFILE_STORAGE", 6)),
        (IndeterminateWriteError, "PROFILE_UNCERTAIN", ("PROFILE_UNCERTAIN", 10)),
    ],
)
def test_private_storage_diagnostics(
    tmp_path: Path,
    fault: type[Exception],
    private: str,
    diagnostic: tuple[str, int],
) -> None:
    """Report one fixed classification even if the private observer fails."""
    Profiles(FileProfiles(tmp_path)).create("existing", {"cpu": 2})
    snapshot = tmp_path / "khufu/profiles.json"
    previous = snapshot.read_bytes()
    canary = secrets.token_hex(16)
    callback = mock.Mock(side_effect=RuntimeError(canary))
    factory = mock.Mock(return_value="req_mutation")
    context = Invocation(
        functools.partial(console.dispatch, env={"XDG_CONFIG_HOME": str(tmp_path)}),
        factory,
        callback,
    )
    out, err = io.StringIO(), io.StringIO()
    with mock.patch.object(FileProfiles, "change", side_effect=fault(canary)):
        status = invoke(["profile", "create", "local"], context, stdout=out, stderr=err)
    assert not out.getvalue(), "Failure polluted stdout"
    raw = err.getvalue()
    assert canary not in raw, "Leaked private fault"
    assert (json.loads(raw)["error"]["code"], status) == diagnostic, (
        "Observer changed storage diagnostic or exit"
    )
    if private != diagnostic[0]:
        assert private not in raw, "Leaked private classification"
    assert "req_mutation" not in raw, "Leaked request identifier"
    assert snapshot.read_bytes() == previous, "Failed edit changed the snapshot"
    factory.assert_called_once_with()
    callback.assert_called_once_with(
        private, "profile.create", "storage", "req_mutation"
    )


def test_invalid_identity_blocks_storage(tmp_path: Path) -> None:
    """An invalid factory result cannot initiate even a profile mutation."""
    observer = mock.Mock()
    factory = mock.Mock(return_value="req bad")
    config = {"XDG_CONFIG_HOME": str(tmp_path)}
    operation = mock.Mock(wraps=functools.partial(console.dispatch, env=config))
    context = Invocation(operation, factory, observer)
    out, err = io.StringIO(), io.StringIO()
    args = ["profile", "create", "local", "--cpu", "2"]
    with mock.patch.object(FileProfiles, "change") as change:
        status = invoke(args, context, stdout=out, stderr=err)
    factory.assert_called_once_with()
    operation.assert_not_called()
    change.assert_not_called()
    observer.assert_not_called()
    assert status == 70, "Invalid identity accepted"
    assert not out.getvalue(), "Partial response"
    assert json.loads(err.getvalue())["error"]["code"] == "INTERNAL_ERROR", "Wrong code"


def test_missing_account_home(capsys: pytest.CaptureFixture[str]) -> None:
    """Unavailable account information must not select the working directory."""
    with (
        mock.patch.object(console, "os", environ={}),
        mock.patch.object(Path, "home", side_effect=RuntimeError("unavailable")),
        mock.patch.object(sys, "argv", ["khufu", "agent-context", "--json"]),
    ):
        status = console.main()
    out, err = capsys.readouterr()
    assert status == 6, "Missing home did not fail closed"
    assert not out, "Partial inventory"
    code = json.loads(err)["error"]["code"]
    assert code == "CONTEXT_INVENTORY_UNAVAILABLE", "Wrong inventory error"
