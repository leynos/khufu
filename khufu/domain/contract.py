"""Represent validated application contracts as immutable domain values.

Schema decoders construct these types, and application services consume them
without depending on filesystems, consumer imports, or command adapters.
"""

import dataclasses as dc
import re
import typing as typ
import urllib.parse as urls
from pathlib import PurePosixPath

from khufu.domain.checks import CATEGORIES, identifier, prioritize

QUANTITY = r"[1-9][0-9]*(?:Ki|Mi|Gi|Ti)"
ENVIRONMENT_NAME = r"[A-Z_][A-Z0-9_]*"
PROTOCOLS = ("redis",)
TOPOLOGIES = ("single-primary",)
IDENTIFIER = r"[a-z0-9][a-z0-9_-]*"
BINDING = r"[A-Za-z_][A-Za-z0-9_-]*(?:\.[A-Za-z_][A-Za-z0-9_-]*)*"
CODECS = {
    "postgres.application-uri": ("postgresql-uri", "postgresql-asyncpg-uri"),
    "cache.application-uri": ("redis-uri",),
}


def checkout_path(value: str) -> bool:
    """Require a relative path without traversal.

    Returns
    -------
    bool
        True for a chart directory such as charts/app.
    """
    if not value.strip() or not value.isprintable():
        return False
    path = PurePosixPath(value)
    return not path.is_absolute() and ".." not in path.parts


def health_path(value: str) -> bool:
    """Check HTTP path syntax before inspecting decoded parent segments.

    Returns
    -------
    bool
        True for /health or /ready%20now, false for //host or /a?b.
    """
    if not re.fullmatch(
        r"/(?!/)(?:[A-Za-z0-9._~!$&'()*+,;=:@/-]|%[0-9A-Fa-f]{2})*", value
    ):
        return False
    return b".." not in urls.unquote_to_bytes(value).split(b"/")


def container_path(value: str) -> bool:
    """Check a container mount path without consulting the host.

    Returns
    -------
    bool
        True for /tmp or /var/data.
    """
    return (
        value.isprintable()
        and value.startswith("/")
        and ".." not in PurePosixPath(value).parts
    )


def instances_valid(value: object) -> typ.TypeGuard[int]:
    """Accept positive integers only.

    Returns
    -------
    bool
        True for 1 and false for True.
    """
    return type(value) is int and value >= 1


def version_valid(value: object) -> bool:
    """Check the application schema version.

    Returns
    -------
    bool
        True only for the integer 1.
    """
    return instances_valid(value) and value == 1


def _require(*, valid: bool) -> None:
    """Keep invalid values out of direct construction and error messages.

    Raises
    ------
    ValueError
        For example, on an undeclared service reference.
    """
    if not valid:
        message = "Invalid application requirement"
        raise ValueError(message)


def _identifier(value: str) -> bool:
    """Check a service, check or application name.

    Returns
    -------
    bool
        True for app-1.
    """
    return bool(re.fullmatch(IDENTIFIER, value))


def _distinct(values: tuple[str, ...]) -> None:
    """Require an immutable sequence of distinct valid items, preserving order."""
    _require(valid=isinstance(values, tuple) and len(values) == len(set(values)))


CheckoutPath = typ.NewType("CheckoutPath", str)
ContainerPath = typ.NewType("ContainerPath", str)


def _input(value: str) -> CheckoutPath:
    """Check lexical containment before assigning the input role.

    Returns
    -------
    CheckoutPath
        A reference such as charts/app, pending physical containment checks.
    """
    _require(valid=checkout_path(value))
    return CheckoutPath(value)


class UnavailableInputError(ValueError):
    """Identify an inaccessible declaration or referenced application input."""

    def __init__(self, field: tuple[str, ...] = ()) -> None:
        """Use an empty location for the declaration and never retain its path."""
        super().__init__("Unavailable application input")
        self.field = field


@dc.dataclass(frozen=True, slots=True, init=False)
class Image:
    """Repository-relative build inputs."""

    context: CheckoutPath
    dockerfile: CheckoutPath

    def __init__(self, context: str, dockerfile: str) -> None:
        """Interpret both build inputs relative to the application root."""
        object.__setattr__(self, "context", _input(context))
        object.__setattr__(self, "dockerfile", _input(dockerfile))


@dc.dataclass(frozen=True, slots=True)
class Bindings:
    """Dotted paths into application-owned chart values."""

    image_repository: str
    image_tag: str
    image_pull_policy: str
    application_secret: str
    ingress_enabled: str | None
    ingress_host: str | None

    def __post_init__(self) -> None:
        """Enforce bindings invariants for every caller."""
        _require(valid=(self.ingress_enabled is None) == (self.ingress_host is None))
        paths = (
            self.image_repository,
            self.image_tag,
            self.image_pull_policy,
            self.application_secret,
        )
        _require(valid=all(re.fullmatch(BINDING, path) for path in paths))
        for path in (self.ingress_enabled, self.ingress_host):
            _require(valid=path is None or bool(re.fullmatch(BINDING, path)))


@dc.dataclass(frozen=True, slots=True, init=False)
class Chart:
    """Application chart and ordered values overlays."""

    path: CheckoutPath
    values: tuple[CheckoutPath, ...]
    bindings: Bindings

    def __init__(self, path: str, values: tuple[str, ...], bindings: Bindings) -> None:
        """Retain the declared order of distinct overlay references."""
        _distinct(values)
        object.__setattr__(self, "path", _input(path))
        object.__setattr__(self, "values", tuple(map(_input, values)))
        object.__setattr__(self, "bindings", bindings)


@dc.dataclass(frozen=True, slots=True)
class Postgres:
    """Database and storage requirements for the shared service."""

    database: str
    owner: str
    instances: int
    storage: str

    def __post_init__(self) -> None:
        """Enforce postgres invariants for every caller."""
        _require(valid=_identifier(self.database) and _identifier(self.owner))
        _require(valid=instances_valid(self.instances))
        _require(valid=bool(re.fullmatch(QUANTITY, self.storage)))


@dc.dataclass(frozen=True, slots=True)
class Cache:
    """Cache client requirements."""

    client_protocol: str
    topology: str

    def __post_init__(self) -> None:
        """Enforce cache invariants for every caller."""
        _require(
            valid=self.client_protocol in PROTOCOLS and self.topology in TOPOLOGIES
        )


@dc.dataclass(frozen=True, slots=True)
class Variable:
    """A Secret reference and its required representation."""

    name: str
    source: str
    codec: str

    def __post_init__(self) -> None:
        """Enforce variable invariants for every caller."""
        _require(valid=bool(re.fullmatch(ENVIRONMENT_NAME, self.name)))
        _require(valid=self.codec in CODECS.get(self.source, ()))


@dc.dataclass(frozen=True, slots=True)
class Health:
    """Application endpoint paths."""

    live: str | None
    ready: str | None

    def __post_init__(self) -> None:
        """Enforce health invariants for every caller."""
        for path in (self.live, self.ready):
            _require(valid=path is None or health_path(path))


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

    def __post_init__(self) -> None:
        """Reject dangling references and dependency inversions at construction."""
        _require(valid=self.consistent())

    def consistent(self) -> bool:
        """Verify group membership and order, for example checks.consistent().

        Returns
        -------
        bool
            Every check occurs once in its category and follows its dependencies.
        """
        groups = (self.migrations, self.fixtures, self.functional)
        if not all(isinstance(group, tuple) for group in (*groups, self.ordered)):
            return False
        expected: dict[str, str] = {}
        for category, group in zip(CATEGORIES, groups, strict=True):
            for name in group:
                if not identifier(name) or name in expected:
                    return False
                expected[name] = category
        return _ordered(self.ordered, expected)


def _dependencies_met(edges: tuple[str, ...], seen: dict[str, Check]) -> bool:
    """Require immutable references to checks already visited.

    Returns
    -------
    bool
        True for an empty tuple or valid predecessors.
    """
    return isinstance(edges, tuple) and all(
        identifier(key) and key in seen for key in edges
    )


def _ordered(items: tuple[Check, ...], expected: dict[str, str]) -> bool:
    """Verify the one-to-one mapping in a single forward pass.

    Returns
    -------
    bool
        True only if every dependency has already been accepted.
    """
    seen: dict[str, Check] = {}
    for item in items:
        if not isinstance(item, Check) or not identifier(item.identifier):
            return False
        if not all((
            item.identifier not in seen,
            expected.get(item.identifier) == item.category,
            _dependencies_met(item.dependencies, seen),
        )):
            return False
        seen[item.identifier] = item
    if seen.keys() != expected.keys():
        return False
    return items == prioritize({key: seen[key] for key in expected})


@dc.dataclass(frozen=True, slots=True, init=False)
class Storage:
    """Container requirements, distinct from local checkout paths."""

    writable_paths: tuple[ContainerPath, ...]
    persistence_required: bool

    def __init__(
        self, writable_paths: tuple[str, ...], persistence_required: object
    ) -> None:
        """Keep writable mounts separate from checkout inputs."""
        _require(valid=isinstance(persistence_required, bool))
        _distinct(writable_paths)
        _require(valid=all(map(container_path, writable_paths)))
        object.__setattr__(
            self, "writable_paths", tuple(map(ContainerPath, writable_paths))
        )
        object.__setattr__(self, "persistence_required", persistence_required)


@dc.dataclass(frozen=True, slots=True)
class Contract:
    """V1 requirements. Require unique bindings to declared services."""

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

    def __post_init__(self) -> None:
        """Enforce contract invariants for every caller."""
        _require(
            valid=version_valid(self.schema_version) and _identifier(self.application)
        )
        _require(valid=isinstance(self.environment, tuple))
        _distinct(tuple(item.name for item in self.environment))
        services = {
            "postgres.application-uri": self.postgres,
            "cache.application-uri": self.cache,
        }
        _require(
            valid=all(services[item.source] is not None for item in self.environment)
        )
