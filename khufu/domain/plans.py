"""Freeze validated planning inputs without performing their effects.

Use the existing image evidence and ledger identity types. Only a closed
semantic projection leaves this module, excluding execution metadata, raw
configuration and application-owned commands.
"""

import dataclasses as dc
import json
import re
import typing as typ

from khufu.domain.checks import valid_source_revision
from khufu.domain.image_receipts import ImageReceipt
from khufu.domain.jobs import Effect
from khufu.domain.ledger import Digest
from khufu.domain.releases import valid_secret_name

if typ.TYPE_CHECKING:
    from khufu.domain.image_export import Manifest
    from khufu.domain.images import ImagePlan

_VERSION_PARTS = 3
MAX_PLAN_BYTES = 1 << 20

type Version = tuple[int, int, int]
type Interval = tuple[Version, Version]


@dc.dataclass(frozen=True, slots=True)
class Binding:
    """One public chart reference. An absent key denotes envFrom."""

    path: str
    secret: str
    variable: str
    key: str | None = None


@dc.dataclass(frozen=True, slots=True)
class Selection:
    """Commit to a reviewed declaration without granting execution authority."""

    identifier: str
    declaration: Digest
    executor: str
    authorization: Digest | None = None


@dc.dataclass(frozen=True, slots=True)
class Compatibility:
    """Already normalized closed intervals for the exact locked node."""

    lock: Digest
    platform: str
    node: Version
    ranges: dict[str, Interval]


@dc.dataclass(frozen=True, slots=True)
class Inputs:
    """Transient composition of one snapshot, never a serializable receipt."""

    application: str
    revision: str
    contract: Digest
    settings: Digest
    suite: str
    build: ImagePlan
    receipt: ImageReceipt
    manifest: Manifest
    chart: str
    overlays: tuple[str, ...]
    bindings: tuple[Binding, ...]
    compatibility: Compatibility
    checks: tuple[Selection, ...]
    effects: tuple[Effect, ...]

    def image_record(self) -> dict[str, str | None]:
        """Bind the source image to the exact attempt without retaining its tag.

        Returns
        -------
        dict
            Stable build and manifest inputs only.

        Raises
        ------
        ValueError
            For failed, stale or mismatched build evidence.
        """
        receipt = self.receipt
        expected = ImageReceipt.reserve(self.build)
        if (
            not self.manifest.describes(receipt)
            or dc.replace(expected, phase=receipt.phase, identity=receipt.identity)
            != receipt
        ):
            msg = "Inconsistent image receipt"
            raise ValueError(msg)
        return {
            "fingerprint": receipt.fingerprint,
            "platform": receipt.platform,
            "recipe": Digest.of(receipt.recipe.encode()).value.hex(),
            "arguments": receipt.arguments.value.hex(),
            "identity": receipt.identity,
            "manifest": self.manifest.digest,
        }


def _identifier(value: object) -> bool:
    """Check public application and check IDs before encoding.

    Returns
    -------
    bool
        True for identifiers such as episodic.
    """
    return (
        isinstance(value, str)
        and re.fullmatch(r"[a-z0-9][a-z0-9_-]*", value) is not None
    )


def valid_version(value: object, *, encoded: bool = False) -> bool:
    """Exclude numeric aliases from ordered version triples.

    Returns
    -------
    bool
        Whether a version can participate in interval comparisons.
    """
    return (
        isinstance(value, list if encoded else tuple)
        and len(value) == _VERSION_PARTS
        and all(type(part) is int and part >= 0 for part in value)
    )


def _compatible(facts: Compatibility, platform: str) -> bool:
    """Check membership of the one locked version in every resolved range.

    Returns
    -------
    bool
        False if any chart or operator excludes the locked node.
    """
    required = (
        isinstance(facts.lock, Digest),
        facts.platform == platform,
        valid_version(facts.node),
        "chart" in facts.ranges,
        all(map(_identifier, facts.ranges)),
    )
    if not all(required):
        return False
    return all(
        valid_version(low) and valid_version(high) and low <= facts.node <= high
        for low, high in facts.ranges.values()
    )


def valid_binding(item: Binding) -> bool:
    """Check references without accepting any field for a Secret value.

    Returns
    -------
    bool
        Whether names have the expected public syntax.
    """
    return all((
        re.fullmatch(r"[a-zA-Z0-9_-]+(?:\.[a-zA-Z0-9_-]+)*", item.path),
        valid_secret_name(item.secret),
        re.fullmatch(r"[A-Z_][A-Z_0-9]*", item.variable),
        item.key is None or re.fullmatch(r"[a-zA-Z0-9_.-]+", item.key),
    ))


def _checks(items: tuple[Selection, ...]) -> list[dict[str, str | None]]:
    """Record ordered commitments, with an explicit review for host checks.

    Returns
    -------
    list
        Public check names and digest references.

    Raises
    ------
    ValueError
        If identifiers repeat or review evidence and executor disagree.
    """
    result = []
    seen = set()
    for item in items:
        valid = (
            _identifier(item.identifier),
            item.identifier not in seen,
            item.executor in {"host", "job"},
            isinstance(item.declaration, Digest),
            isinstance(item.authorization, Digest | None),
            (item.executor == "host") == isinstance(item.authorization, Digest),
        )
        if not all(valid):
            msg = "Invalid check selection"
            raise ValueError(msg)
        seen.add(item.identifier)
        result.append({
            "id": item.identifier,
            "executor": item.executor,
            "declaration": item.declaration.value.hex(),
            "authorization": item.authorization.value.hex()
            if item.authorization
            else None,
        })
    return result


@dc.dataclass(frozen=True, slots=True)
class FrozenPlan:
    """Canonical redacted semantic bytes and their ledger identity."""

    encoding: bytes

    def __init__(self, inputs: Inputs) -> None:
        """Accept only the closed typed projection, never caller-provided bytes.

        Raises
        ------
        ValueError
            When the complete projection exceeds the storage budget.
        """
        encoded = _encode(inputs)
        if len(encoded) > MAX_PLAN_BYTES:
            message = "Plan exceeds storage bound"
            raise ValueError(message)
        object.__setattr__(self, "encoding", encoded)

    def matches(self, expected: Digest) -> bool:
        """Check storage bounds before hashing a plan at the writer boundary.

        Returns
        -------
        bool
            Whether this immutable body belongs to the supplied digest.
        """
        return (
            type(self.encoding) is bytes
            and 0 < len(self.encoding) <= MAX_PLAN_BYTES
            and self.digest == expected
        )

    @property
    def digest(self) -> Digest:
        """Hash exactly the immutable bytes intended for later review.

        Returns
        -------
        Digest
            A stable ledger identity independent of generated plan IDs.
        """
        return Digest.of(self.encoding)


def _valid_inputs(inputs: Inputs) -> bool:
    """Check the closed vocabulary before projecting public fields.

    Returns
    -------
    bool
        False for an invalid application, reference, suite or effect.
    """
    valid = (
        _identifier(inputs.application),
        isinstance(inputs.contract, Digest),
        isinstance(inputs.settings, Digest),
        valid_source_revision(inputs.revision),
        inputs.suite in {"contract", "smoke", "integration"},
        all(
            re.fullmatch(r"[0-9a-f]{64}", pin)
            for pin in (inputs.chart, *inputs.overlays)
        ),
        all(map(valid_binding, inputs.bindings)),
        all(isinstance(effect, Effect) for effect in inputs.effects),
    )
    return all(valid)


def freeze(inputs: Inputs) -> FrozenPlan:
    """Compose the semantic projection of validated, resolved inputs.

    For example, two equivalent builds with different attempt tags yield
    identical bytes. No command, receipt metadata or build argument is copied.

    Returns
    -------
    FrozenPlan
        The version-one domain representation, independent of CLI metadata.

    """
    return FrozenPlan(inputs)


def _encode(inputs: Inputs) -> bytes:
    """Encode the complete validated projection for the ledger.

    Returns
    -------
    bytes
        Canonical JSON without any inputs outside the schema.

    Raises
    ------
    ValueError
        If platform or public fields are inconsistent.
    """
    facts = dc.replace(inputs.compatibility, ranges=dict(inputs.compatibility.ranges))
    if not _compatible(facts, inputs.build.parameters.platform):
        msg = "Incompatible platform"
        raise ValueError(msg)
    if not _valid_inputs(inputs):
        msg = "Invalid plan inputs"
        raise ValueError(msg)
    document = {
        "schema_version": 1,
        "application": inputs.application,
        "revision": inputs.revision,
        "contract": inputs.contract.value.hex(),
        "settings": inputs.settings.value.hex(),
        "suite": inputs.suite,
        "image": inputs.image_record(),
        "chart": inputs.chart,
        "overlays": inputs.overlays,
        "bindings": [
            {"variable": b.variable, "path": b.path, "key": b.key, "secret": b.secret}
            for b in inputs.bindings
        ],
        "compatibility": {
            "lock": facts.lock.value.hex(),
            "node": facts.node,
            "ranges": facts.ranges,
        },
        "checks": _checks(inputs.checks),
        "effects": [effect.name for effect in inputs.effects],
    }
    return json.dumps(document, sort_keys=True, separators=(",", ":")).encode()
