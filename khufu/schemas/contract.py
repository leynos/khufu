"""Decode application contracts without consulting consumer code or paths.

Validate closed tables through khufu.schemas.contract_fields and construct
khufu.domain.contract values for discovery and in-memory callers.
"""

import dataclasses as dc
import re
import tomllib

from khufu.domain import contract as model
from khufu.schemas.contract_fields import (
    ContractError,
    Table,
    checkout_path,
    container_path,
    health_path,
)


def _bindings(table: Table) -> model.Bindings:
    """Validate chart paths, including a complete optional ingress pair.

    Returns
    -------
    model.Bindings
        Application-specific chart paths.
    """
    table.closed(
        "image_repository",
        "image_tag",
        "image_pull_policy",
        "application_secret",
        "ingress_enabled",
        "ingress_host",
    )
    ingress = bool({"ingress_enabled", "ingress_host"} & table.data.keys())
    return model.Bindings(
        table.text("image_repository", model.BINDING),
        table.text("image_tag", model.BINDING),
        table.text("image_pull_policy", model.BINDING),
        table.text("application_secret", model.BINDING),
        table.text("ingress_enabled", model.BINDING) if ingress else None,
        table.text("ingress_host", model.BINDING) if ingress else None,
    )


def _chart(table: Table) -> model.Chart:
    """Read the chart and its overlay order.

    Returns
    -------
    model.Chart
        Chart inputs and bindings.
    """
    table.closed(*(field.name for field in dc.fields(model.Chart)))
    return model.Chart(
        table.path("path"),
        table.strings("values", checkout_path),
        _bindings(table.child("bindings")),
    )


def _postgres(services: Table) -> model.Postgres | None:
    """Read optional database requirements.

    Returns
    -------
    model.Postgres | None
        The requested service if present.

    Raises
    ------
    ContractError
        On invalid instance counts.
    """
    if "postgres" not in services.data:
        return None
    table = services.child("postgres")
    table.closed("database", "owner", "instances", "storage")
    count = table.data.get("instances")
    if not model.instances_valid(count):
        raise ContractError(table.at("instances"))
    return model.Postgres(
        table.text("database", model.IDENTIFIER),
        table.text("owner", model.IDENTIFIER),
        count,
        table.text("storage", model.QUANTITY),
    )


def _cache(services: Table) -> model.Cache | None:
    """Accept only the supported client shape.

    Returns
    -------
    model.Cache | None
        The requested cache if present.
    """
    if "cache" not in services.data:
        return None
    table = services.child("cache")
    table.closed("client_protocol", "topology")
    return model.Cache(
        table.choice("client_protocol", model.PROTOCOLS),
        table.choice("topology", model.TOPOLOGIES),
    )


def _variables(table: Table, services: Table) -> tuple[model.Variable, ...]:
    """Bind service references to codecs without fetching credentials.

    Returns
    -------
    tuple[model.Variable, ...]
        Bindings sorted by environment name.

    Raises
    ------
    ContractError
        For invalid environment identifiers.
    """
    sources = tuple(f"{name}.application-uri" for name in services.data)
    result = []
    for name in sorted(table.data):
        if not re.fullmatch(model.ENVIRONMENT_NAME, name):
            raise ContractError(table.pointer)
        child = table.child(name)
        child.closed("source", "codec")
        source = child.choice("source", sources)
        result.append(
            model.Variable(name, source, child.choice("codec", model.CODECS[source]))
        )
    return tuple(result)


def _health(table: Table) -> model.Health:
    """Retain optional health paths.

    Returns
    -------
    model.Health
        The declared endpoints.

    Raises
    ------
    ContractError
        On an invalid path.
    """
    table.closed(*(field.name for field in dc.fields(model.Health)))
    paths = {}
    for key in sorted(table.data):
        value = table.text(key)
        if not health_path(value):
            raise ContractError(table.at(key))
        paths[key] = value
    return model.Health(paths.get("live"), paths.get("ready"))


def _storage(table: Table) -> model.Storage:
    """Separate writable mount requirements from checkout inputs.

    Returns
    -------
    model.Storage
        The container requirements.

    Raises
    ------
    ContractError
        On a non-boolean persistence flag.
    """
    table.closed(*(field.name for field in dc.fields(model.Storage)))
    persistent = table.data.get("persistence_required", False)
    if not isinstance(persistent, bool):
        raise ContractError(table.at("persistence_required"))
    return model.Storage(
        table.strings("writable_paths", container_path), persistence_required=persistent
    )


def _checks(table: Table) -> model.Checks:
    """Read identifiers without authorizing any operation.

    Returns
    -------
    model.Checks
        Check references by category.
    """
    categories = tuple(field.name for field in dc.fields(model.Checks))
    table.closed(*categories)
    return model.Checks(
        *(
            table.strings(key, lambda text: bool(re.fullmatch(model.IDENTIFIER, text)))
            for key in categories
        )
    )


def version_one_document(data: bytes) -> Table:
    """Separate malformed TOML from unknown schema versions.

    Returns
    -------
    Table
        The root of a version 1 document.

    Raises
    ------
    ContractError
        On invalid data or unsupported version.
    """
    try:
        table = Table(tomllib.loads(data.decode("utf-8")))
    except ValueError, RecursionError:
        raise ContractError("") from None
    version = table.data.get("schema_version")
    if not model.version_valid(version):
        raise ContractError("/schema_version", ("1",))
    return table


# Fixed v1 vocabulary for the anti-drift rules in design section 4.2.
_INFRASTRUCTURE_FIELDS = (
    "chart_version",
    "cluster_engine",
    "controller_image",
    "kind",
    "lifecycle_hook",
    "operator",
    "raw_manifest",
    "readiness_algorithm",
)


def decode(data: bytes) -> model.Contract:
    """Decode v1 TOML into immutable data.

    Returns
    -------
    model.Contract
        The complete application requirements.

    Examples
    --------
    Calling decode with the section 6.2 example returns application corbusier.
    """
    root = dc.replace(version_one_document(data), forbidden=_INFRASTRUCTURE_FIELDS)
    root.closed(
        "schema_version",
        "application",
        "image",
        "chart",
        "services",
        "environment",
        "health",
        "checks",
        "storage",
    )
    image = root.child("image")
    image.closed("context", "dockerfile")
    services = root.child("services", optional=True)
    services.closed("postgres", "cache")
    return model.Contract(
        root.text("application", model.IDENTIFIER),
        model.Image(image.path("context"), image.path("dockerfile")),
        _chart(root.child("chart")),
        _postgres(services),
        _cache(services),
        _variables(root.child("environment", optional=True), services),
        _health(root.child("health", optional=True)),
        _checks(root.child("checks", optional=True)),
        _storage(root.child("storage", optional=True)),
    )


def decode_requirements(data: bytes) -> model.Contract:
    """Adapt the fixed decoder for discovery without exposing wire diagnostics.

    Invalid declarations surface as domain errors with an empty field tuple
    for the document root.

    Returns
    -------
    model.Contract
        The same checked declaration as decode(data).
    """
    try:
        return decode(data)
    except ContractError as error:
        refusal = error.reason
    raise refusal
