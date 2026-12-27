"""Project public command facts without consulting private configuration."""

import dataclasses as dc
import typing as typ

from khufu.cli.descriptors import COMMANDS, Command, Effect

if typ.TYPE_CHECKING:
    from khufu.cli.registry import Request


@dc.dataclass(frozen=True, slots=True)
class Inventory:
    """Supply only public application and profile IDs from discovery."""

    applications: tuple[str, ...] = ()
    profiles: tuple[str, ...] = ()


def _contract(item: Command) -> dict[str, object]:
    """Explain potential effects before any dry run or authorization.

    Returns
    -------
    dict[str, object]
        Public metadata projected from a single descriptor.
    """
    return {
        "schemas": item.schemas,
        "execution": item.execution,
        "network": item.network,
        "local_write": item.effect != Effect.READ,
        "cluster_write": item.submits,
        "destructive": item.effect == Effect.DESTRUCTIVE,
        "submits": item.submits,
        "idempotency": "scoped key, conflict on changed plan hash"
        if item.submits
        else None,
        "enums": {p.flag or p.name: p.choices for p in item.parameters if p.choices},
        "examples": item.examples,
    }


def _commands(selector: object, *, detail: bool) -> list[dict[str, object]]:
    """Restrict the command set before expanding contracts.

    Returns
    -------
    list[dict[str, object]]
        Matching commands in registry order.

    Raises
    ------
    ValueError
        No registered command matches the selection.
    """
    commands = []
    for item in COMMANDS:
        name = " ".join(item.path)
        if selector is not None and selector != name:
            continue
        entry: dict[str, object] = {"name": name, "effect": item.effect.value}
        if detail or selector is not None:
            entry.update(_contract(item))
        commands.append(entry)
    if not commands:
        msg = "Unknown command selection"
        raise ValueError(msg)
    return commands


def agent_context(
    request: Request, inventory: Inventory = Inventory()
) -> dict[str, object]:
    """Build the public index or expand selected contracts.

    Returns
    -------
    dict[str, object]
        A payload for the shared bounded response writer.

    Raises
    ------
    ValueError
        An unknown selection was requested.

    Examples
    --------
    >>> from khufu.cli.registry import build_app, parse_request
    >>> query = parse_request(build_app(), ["agent-context"])
    >>> agent_context(query)["profiles"]
    []
    """
    options = request.values
    application = options.get("application")
    if application is not None and application not in inventory.applications:
        msg = "Unknown application selection"
        raise ValueError(msg)
    applications = (
        sorted(set(inventory.applications)) if application is None else [application]
    )
    return {
        "schema_versions": {"agent-context": "1.0"},
        "commands": _commands(
            options.get("command"), detail=options.get("detail") is True
        ),
        "profiles": sorted(set(inventory.profiles)),
        "applications": applications,
    }
