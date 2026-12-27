"""Represent validated application contracts as immutable domain values.

Schema decoders construct these types, and application services consume them
without depending on filesystems, consumer imports, or command adapters.
"""

import dataclasses as dc


class UnavailableInputError(ValueError):
    """Identify an inaccessible declaration or referenced checkout input."""

    def __init__(self, field: tuple[str, ...] = ()) -> None:
        """Use an empty location for the declaration and never retain its path."""
        super().__init__("Unavailable application input")
        self.field = field


@dc.dataclass(frozen=True, slots=True)
class Image:
    """Repository-relative build inputs."""

    context: str
    dockerfile: str


@dc.dataclass(frozen=True, slots=True)
class Bindings:
    """Dotted paths into application-owned chart values."""

    image_repository: str
    image_tag: str
    image_pull_policy: str
    application_secret: str
    ingress_enabled: str | None
    ingress_host: str | None


@dc.dataclass(frozen=True, slots=True)
class Chart:
    """Application chart and ordered values overlays."""

    path: str
    values: tuple[str, ...]
    bindings: Bindings


@dc.dataclass(frozen=True, slots=True)
class Postgres:
    """Database and storage requirements for the shared service."""

    database: str
    owner: str
    instances: int
    storage: str


@dc.dataclass(frozen=True, slots=True)
class Cache:
    """Cache client requirements."""

    client_protocol: str
    topology: str


@dc.dataclass(frozen=True, slots=True)
class Variable:
    """A Secret reference and its required representation."""

    name: str
    source: str
    codec: str


@dc.dataclass(frozen=True, slots=True)
class Health:
    """Application endpoint paths."""

    live: str | None
    ready: str | None


@dc.dataclass(frozen=True, slots=True)
class Check:
    """A closed, inert declaration identified within one application."""

    identifier: str
    category: str
    dependencies: tuple[str, ...]
    executor: str
    deadline_seconds: int
    required: bool
    result_schema: str
    artefacts: tuple[str, ...]
    entrypoint: str | None
    image: str | None
    secret_refs: tuple[str, ...]


@dc.dataclass(frozen=True, slots=True)
class Checks:
    """Inert check identifiers, never command lines."""

    migrations: tuple[str, ...]
    fixtures: tuple[str, ...]
    functional: tuple[str, ...]
    ordered: tuple[Check, ...]


@dc.dataclass(frozen=True, slots=True)
class Storage:
    """Container requirements, distinct from local checkout paths."""

    writable_paths: tuple[str, ...]
    persistence_required: bool


@dc.dataclass(frozen=True, slots=True)
class Contract:
    """V1 requirements. The schema decoder validates inputs before construction."""

    application: str
    image: Image
    chart: Chart
    postgres: Postgres | None
    cache: Cache | None
    environment: tuple[Variable, ...]
    health: Health
    checks: Checks
    storage: Storage
    schema_version: int = 1
