"""Resolve a closed vocabulary of host preferences without inspecting the host.

Profile services supply named layers of settings. This module validates public
profile names, positive resource budgets and enumerated preferences, including
values hidden by higher-priority layers. Resolution retains the first value
and its source for each key so the CLI can explain the effective settings.
Storage and host inspection remain outside the domain.
"""

import re
import typing as typ

if typ.TYPE_CHECKING:
    import collections.abc as cabc

type Settings = dict[str, int | str]
type Records = dict[str, Settings]
type Effective = dict[str, dict[str, str | int]]

BUDGETS = ("cpu", "memory_mib", "disk_mib", "deadline_seconds")
DELIVERIES = ("stdout", "file")
SETTINGS = (*BUDGETS, "delivery")
_PREFERENCES = {("delivery", method) for method in DELIVERIES}
MAX_BUDGET = 2**31 - 1
_NAME = re.compile(r"[a-z][a-z0-9]*(?:-[a-z0-9]+)*")
_MAX_NAME = 32


class InvalidProfileError(ValueError):
    """Invalid or potentially sensitive profile data."""

    def __init__(self, key: str = "") -> None:
        """Keep only known setting names, for example cpu."""
        super().__init__()
        self.setting = key if key in SETTINGS else None


class MissingProfileError(LookupError):
    """The selected profile does not exist."""


class ConflictError(ValueError):
    """A profile already owns this name."""


def profile_name(value: object) -> str:
    """Check a public identifier, for example profile_name("local").

    Returns
    -------
    str
        Validated identifier.

    Raises
    ------
    InvalidProfileError
        Invalid syntax or recognizable credential prefix.
    """
    if not isinstance(value, str) or len(value) > _MAX_NAME:
        raise InvalidProfileError
    if not _NAME.fullmatch(value) or value.startswith((
        "sk-",
        "xoxb-",
        "xoxp-",
        "ghp-",
    )):
        raise InvalidProfileError
    return value


def _value(key: str, value: object) -> str | int:
    """Check one member of the closed preference vocabulary.

    Returns
    -------
    str | int
        A known delivery method or a positive budget.

    Raises
    ------
    InvalidProfileError
        The key or value is outside the vocabulary.
    """
    if isinstance(value, str):
        valid = (key, value) in _PREFERENCES
    elif type(value) is int:
        valid = key in BUDGETS and 1 <= value <= MAX_BUDGET
    else:
        raise InvalidProfileError(key)
    if not valid:
        raise InvalidProfileError(key)
    return value


def settings(values: cabc.Mapping[str, object]) -> Settings:
    """Validate all settings, including shadowed values, e.g. settings({"cpu": 2}).

    Returns
    -------
    Settings
        A fresh map with only positive budgets and enumerated preferences.

    """
    return {key: _value(key, value) for key, value in values.items()}


_ORDER = ("flags", "environment", "profile", "workspace", "application")


def resolve(**layers: cabc.Mapping[str, object]) -> Effective:
    """Keep the first supplied value and its layer for every preference.

    Returns
    -------
    Effective
        For example, resolve(flags={"cpu": 1})["cpu"]["source"] is "flags".

    Raises
    ------
    InvalidProfileError
        A caller supplied an unknown source or tried to change defaults.
    """
    if layers.keys() - set(_ORDER):
        raise InvalidProfileError
    layers["defaults"] = {"delivery": "stdout"}
    result: Effective = {}
    for source in (*_ORDER, "defaults"):
        for key, value in settings(layers.get(source, {})).items():
            result.setdefault(key, {"value": value, "source": source})
    return result
