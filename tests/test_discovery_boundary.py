"""Exercise the discovery collaborators without replacing process globals."""

import functools
import json
from unittest import mock

import pytest

from khufu import console
from khufu.application.workspace import Discovery
from tests.test_app_discovery import PIN
from tests.test_console_context import _invoke

_SOURCE = b"""schema_version = 1
[applications]
episodic = "../episodic"
[toolchain]
distribution = "khufu-cli"
version = "0.1.1"
wheel_sha256 = "{wheel}"
release_lock_sha256 = "{lock}"
"""


@pytest.mark.parametrize("command", [("agent-context",), ("app", "get", "episodic")])
def test_configured_context_requires_pin(
    command: tuple[str, ...], capsys: pytest.CaptureFixture[str]
) -> None:
    """A missing or mismatched pin must stop even the first checkout."""
    calls = mock.Mock()
    source = calls.locate.return_value
    source.read.return_value = (
        _SOURCE
        .decode()
        .format(wheel=PIN.wheel_sha256, lock=PIN.release_lock_sha256)
        .encode()
    )
    discovery = Discovery(calls.locate, calls.select)
    calls.select.return_value = PIN
    invoke = functools.partial(
        _invoke, capsys, main=functools.partial(console.main, discovery=discovery)
    )
    err = json.loads(invoke(5, *command))["error"]
    assert err["code"] == "TOOLCHAIN_PIN_MISMATCH", "Wrong classification"
    assert err["field"] == "/toolchain/version", "Lost mismatched field"
    assert calls.mock_calls == [
        mock.call.locate(),
        mock.call.select(),
        mock.call.locate().read(),
    ], "Unexpected discovery order"
    calls.select.return_value = None
    missing = json.loads(invoke(2, *command))["error"]
    assert missing["code"] == "MISSING_TOOLCHAIN_IDENTITY", "Wrong selection error"
    source.checkout.assert_not_called()


def test_locator_error(capsys: pytest.CaptureFixture[str]) -> None:
    """A lookup error cannot silently produce an index or expose private text."""
    select = mock.Mock()
    discovery = Discovery(mock.Mock(side_effect=OSError("private-canary")), select)
    text = _invoke(
        capsys,
        2,
        "agent-context",
        main=functools.partial(console.main, discovery=discovery),
    )
    select.assert_not_called()
    assert "private-canary" not in text, "Leaked error detail"
    assert json.loads(text)["error"]["code"] == "INVALID_WORKSPACE", "Wrong error"
