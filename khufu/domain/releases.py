"""Compare release ownership and project declared Helm values without effects.

An admitted comparison is local to one observation under a worker lock. It
cannot establish target authentication, acquire a lock, or attest to a Pod.
Only an independently authenticated observation may supply absence evidence.
"""

import copy
import dataclasses as dc
import re
import typing as typ

from khufu.domain.ledger import Digest

if typ.TYPE_CHECKING:
    from khufu.domain.contract import Bindings
    from khufu.domain.image_identity import Imports
    from khufu.domain.image_nodes import Node

_MAX_NAME = 253

type Values = dict[str, str | Values]


@dc.dataclass(frozen=True, slots=True)
class Release:
    """Identify a logical release within its authenticated environment."""

    environment: Digest
    namespace: str
    instance: str
    name: str

    def complete(self) -> bool:
        """Check release scope, for example refusing a missing application instance.

        Returns
        -------
        bool
            Whether every scope component is present.
        """
        return isinstance(self.environment, Digest) and all(
            part.strip() for part in (self.namespace, self.instance, self.name)
        )


@dc.dataclass(frozen=True, slots=True)
class Revision:
    """Describe the last successful ledger revision and its immutable inputs."""

    release: Release
    executor: Digest
    revision: int
    chart: Digest
    image: Digest


@dc.dataclass(frozen=True, slots=True)
class Observation:
    """Corroborate one target with Helm and Flux observations.

    Revision zero denotes confirmed absence. An observer unable to establish
    presence or absence must return no observation. Labels never grant access.
    """

    release: Release
    revision: int
    executor: Digest | None
    flux_absent: bool

    def covers(self, target: Release) -> bool:
        """Check observation scope, for example refusing a Flux claim.

        Returns
        -------
        bool
            Whether this observation can corroborate direct Helm ownership.
        """
        return all((
            self.release == target,
            self.flux_absent is True,
            type(self.revision) is int,
        ))


def permits(
    target: Release,
    executor: Digest,
    record: Revision | None,
    live: Observation | None,
) -> bool:
    """Check direct ownership independently of target, lock and import checks.

    For example, permits(target, executor, None, None) refuses unknown state.

    Returns
    -------
    bool
        Whether a fresh install or same-executor upgrade has consistent evidence.
    """
    if not isinstance(executor, Digest) or not target.complete():
        return False
    if live is None or not live.covers(target):
        return False
    if record is None:
        return live.revision == 0 and live.executor is None
    return all((
        record.release == target,
        record.executor == executor == live.executor,
        type(record.revision) is int,
        live.revision > 0,
        record.revision == live.revision,
    ))


class BindingError(ValueError):
    """Refuse ambiguous paths, invalid references or unavailable image evidence."""


def _insert(values: Values, path: str, value: str) -> None:
    """Insert a declared field, for example image.tag, without overwriting.

    Raises
    ------
    BindingError
        If another declared field occupies the path or its parent.
    """
    *parents, key = path.split(".")
    for part in parents:
        child = values.setdefault(part, {})
        if isinstance(child, str):
            msg = "Overlapping chart bindings"
            raise BindingError(msg)
        values = child
    if key in values:
        msg = "Duplicate chart binding"
        raise BindingError(msg)
    values[key] = value


def valid_secret_name(name: str) -> bool:
    """Check Kubernetes DNS subdomain syntax, for example episodic-local.

    Returns
    -------
    bool
        Whether the name contains only valid reference components.
    """
    return len(name) <= _MAX_NAME and all(
        re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", label)
        for label in name.split(".")
    )


def overrides(
    fields: Bindings,
    secret_name: str,
    imports: Imports,
    current: tuple[Node, ...],
) -> Values:
    """Project validated contract bindings into one in-memory values document.

    For example, a secrets.existingSecretName binding produces a nested mapping.
    The caller supplies only the Secret name, never its contents.

    Returns
    -------
    Values
        Overrides for the imported image and the existing application Secret.

    Raises
    ------
    BindingError
        If evidence is incomplete, a reference invalid or paths overlap.
    """
    if not imports.deployable(current) or not valid_secret_name(secret_name):
        msg = "Unverified chart input"
        raise BindingError(msg)
    repository, tag = imports.export.name.rsplit(":", 1)
    values: Values = {}
    _insert(values, fields.image_repository, repository)
    _insert(values, fields.image_tag, tag)
    _insert(values, fields.image_pull_policy, "Never")
    _insert(values, fields.application_secret, secret_name)
    # Reserve optional fields without supplying an ingress policy.
    reserved = copy.deepcopy(values)
    for path in (fields.ingress_enabled, fields.ingress_host):
        if path is not None:
            _insert(reserved, path, "")
    return values
