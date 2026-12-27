"""Protect registry preflight and example ownership against valid-looking edits."""

import dataclasses as dc
from unittest import mock

import pytest
from cyclopts import CycloptsError

from khufu.cli import registry
from khufu.cli.descriptors import COMMANDS, VOCABULARY

PLAN = next(item for item in COMMANDS if item.path == ("plan", "create"))


@pytest.mark.parametrize(
    ("change", "diagnostic"),
    [
        (
            {"parameters": (*PLAN.parameters, VOCABULARY["identifier"])},
            "Invalid parameter order",
        ),
        ({"effect": "read"}, "Invalid effect"),
        ({"submits": 1}, "Invalid submission"),
        ({"aliases": ("other",)}, "Forbidden command alias"),
        ({"path": ("doctor",)}, "Duplicate command"),
        ({"path": ("doctor", "get")}, "Duplicate command"),
    ],
)
def test_preflight(
    change: dict[str, object], diagnostic: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """No root or subgroup may be allocated before all definitions pass."""
    unexpected_app = mock.Mock(side_effect=AssertionError("Premature registration"))
    monkeypatch.setattr(registry.cyclopts, "App", unexpected_app)
    with pytest.raises(ValueError, match=diagnostic):
        registry.build_app((COMMANDS[0], dc.replace(PLAN, **change)))
    unexpected_app.assert_not_called()


@pytest.mark.parametrize("change", ["contract", "missing", "extra", "type", "invalid"])
def test_example_drift(change: str) -> None:
    """Reject same-path drift, including True being numerically equal to one."""
    first, second = PLAN.examples
    replacements = {
        "contract": (*first[:-2], "contract", "--json"),
        "missing": first[:-1],
        "extra": (*first, "--no-input"),
        "invalid": (*first, "--unknown"),
    }
    broken = dc.replace(PLAN, examples=(replacements.get(change, first), second))
    if change == "type":
        expected, other = PLAN.expected
        altered = tuple((k, 1 if k == "json" else v) for k, v in expected)
        broken = dc.replace(PLAN, expected=(altered, other))
    with pytest.raises(
        ValueError, match=r"Invalid command example.*plan.*create"
    ) as error:
        registry.build_app((broken,))
    if change == "invalid":
        assert isinstance(error.value.__cause__, CycloptsError), "Missing parser cause"
