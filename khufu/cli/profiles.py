"""Translate sparse request values and allowlisted host preferences.

Translate a khufu.cli.registry.Request into a query or edit on
khufu.application.profiles.Profiles. Return khufu.schemas.envelope values
or a page to the shared response writer so storage stays independent of
the command transport.
"""

import dataclasses as dc
import json
import re
import typing as typ

from khufu.domain import profiles as model
from khufu.schemas.bounds import Page
from khufu.schemas.envelope import Success

if typ.TYPE_CHECKING:
    import collections.abc as cabc

    from khufu.application.profiles import Profiles
    from khufu.cli.registry import Request


def _environment(env: cabc.Mapping[str, str]) -> model.Settings:
    """Parse only named host settings, for example KHUFU_CPU=4.

    Returns
    -------
    model.Settings
        Typed overrides with absent variables omitted.

    Raises
    ------
    InvalidProfileError
        A numeric setting has invalid syntax or exceeds ten digits.
    """
    values: model.Settings = {}
    for key in model.SETTINGS:
        raw = env.get(f"KHUFU_{key.upper()}")
        if raw is None:
            continue
        if key == "delivery":
            values[key] = raw
        elif re.fullmatch(r"[0-9]{1,10}", raw):
            values[key] = int(raw)
        else:
            raise model.InvalidProfileError(key)
    return values


def _flags(request: Request) -> dict[str, object]:
    """Collect supplied settings without copying control options.

    Returns
    -------
    dict[str, object]
        For example, --cpu 4 supplies only the cpu field.
    """
    return {key: request.values[key] for key in model.SETTINGS if key in request.values}


class Explanation(typ.TypedDict):
    """Selected name and the winning value and source for each setting."""

    profile: str | None
    settings: model.Effective


def effective(
    request: Request, profiles: Profiles, env: cabc.Mapping[str, str]
) -> Explanation:
    """Explain a parsed profile inspection, plan or run without executing it.

    Returns
    -------
    Explanation
        The selected profile if any, plus each setting and its source.
    """
    selector = "identifier" if request.command.path == ("profile", "get") else "profile"
    selected = request.values.get(selector, env.get("KHUFU_PROFILE"))
    name = None if selected is None else model.profile_name(selected)
    settings = profiles.get(name, flags=_flags(request), environment=_environment(env))
    return {"profile": name, "settings": settings}


class _Names(Page):
    """Render a terminal listing only after the shared selector bounds it."""

    def result(self, items: list[object], cursor: str | None) -> Success:
        """Show the selected names and any continuation.

        Returns
        -------
        Success
            The standard machine page with its public terminal summary.
        """
        lines = [str(name) for name in items] or ["No profiles."]
        if cursor:
            lines.append(f"--cursor {cursor}")
        return dc.replace(super().result(items, cursor), summary="\n".join(lines))


def handle(
    request: Request, profiles: Profiles, env: cabc.Mapping[str, str]
) -> Success | Page:
    """Execute one registry-selected operation, for example profile get local.

    Returns
    -------
    Success | Page
        Safe public data for the shared response writer.
    """
    operation = request.command.path[1]
    if operation in {"list", "get"}:
        return _query(request, profiles, env)
    return _change(request, profiles)


def _query(
    request: Request, profiles: Profiles, env: cabc.Mapping[str, str]
) -> Success | Page:
    """Read an inventory or explain an effective selection.

    Returns
    -------
    Success | Page
        One explanation or a paged inventory of public names.
    """
    if request.command.path[1] == "list":
        names = profiles.names()
        return _Names(names, json.dumps(names))
    result = effective(request, profiles, env)
    return Success(dict(result), summary=json.dumps(result))


def _change(request: Request, profiles: Profiles) -> Success:
    """Apply one explicit profile edit.

    Returns
    -------
    Success
        The affected public identifier.

    Raises
    ------
    InvalidProfileError
        The operation is outside the profile edit vocabulary.
    """
    operation = request.command.path[1]
    name = model.profile_name(request.values.get("identifier"))
    match operation:
        case "create":
            profiles.create(name, _flags(request))
        case "update":
            profiles.update(name, _flags(request))
        case "delete":
            profiles.delete(name)
        case _:
            raise model.InvalidProfileError
    return Success({"profile": name})
