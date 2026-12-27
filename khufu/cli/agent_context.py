"""Project the public command index and expand selected contracts for agents.

Read Command and Effect declarations from khufu.cli.descriptors.COMMANDS and
pair their request schemas with khufu.schemas.envelope.response_schema.
Inventory carries public application and profile IDs from discovery providers
so callers can expose available choices without loading private settings.
"""

import dataclasses as dc
import typing as typ

from khufu.cli.descriptors import COMMANDS, Command, Effect
from khufu.schemas.envelope import response_schema

if typ.TYPE_CHECKING:
    from khufu.cli.registry import Request
    from khufu.domain.contract import Contract


@dc.dataclass(frozen=True, slots=True)
class Inventory:
    """Supply public identifiers when no contract expansion is available."""

    applications: tuple[str, ...] = ()
    profiles: tuple[str, ...] = ()


@dc.dataclass(frozen=True, slots=True)
class VerifiedInventory:
    """Derive application identifiers from the same contracts used for details."""

    contracts: tuple[Contract, ...]
    profiles: tuple[str, ...] = ()

    @property
    def applications(self) -> tuple[str, ...]:
        """Collect the application identifiers in discovery order.

        Returns
        -------
        tuple[str,...]
            For example, the verified Episodic and Ghillie identifiers.
        """
        return tuple(contract.application for contract in self.contracts)


def _request_schema(item: Command) -> dict[str, object]:
    """Describe the parsed arguments without evaluating a command.

    Returns
    -------
    dict[str,object]
        A closed JSON Schema with null flags for positional parameters.
    """
    kinds: dict[type, str] = {str: "string", bool: "boolean", int: "integer"}
    properties = {}
    for parameter in item.parameters:
        field: dict[str, object] = {
            "type": kinds[parameter.kind],
            "x-cli-flag": parameter.flag,
        }
        if parameter.choices:
            field["enum"] = parameter.choices
        properties[parameter.name] = field
    return {
        "type": "object",
        "properties": properties,
        "required": sorted(item.required),
        "additionalProperties": False,
    }


def _contract(item: Command) -> dict[str, object]:
    """Explain potential effects before any dry run or authorization.

    Returns
    -------
    dict[str, object]
        Public metadata projected from a single descriptor.
    """
    return {
        "schemas": item.schemas,
        "request_schema": _request_schema(item),
        "execution": item.execution,
        "network": item.network,
        "local_write": item.local_write,
        "cluster_write": item.cluster_write,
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
    request: Request, inventory: Inventory | VerifiedInventory = Inventory()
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
    detail = options.get("detail") is True
    selector = options.get("command")
    return {
        **(
            {"response_schema": response_schema()}
            if detail or selector is not None
            else {}
        ),
        "schema_versions": {"agent-context": "1.0"},
        "commands": _commands(selector, detail=detail),
        "profiles": sorted(set(inventory.profiles)),
        "applications": applications,
    }
