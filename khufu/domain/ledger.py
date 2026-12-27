"""Immutable identities for the ledger, without storage dependencies."""

import dataclasses as dc
import enum
import hashlib


class LedgerError(Exception):
    """Bounded refusal safe for a caller to report."""


class LedgerBusyError(LedgerError):
    """A bounded attempt could not reserve SQLite's writer."""


class LedgerUniqueError(LedgerError):
    """An existing primary or unique key prevented an insert."""


@dc.dataclass(frozen=True, slots=True)
class Digest:
    """SHA-256 of a canonical identity, never the original value."""

    value: bytes

    def __init__(self, identity: bytes) -> None:
        """Hash caller inputs even when they happen to have digest length."""
        object.__setattr__(self, "value", hashlib.sha256(identity).digest())

    @classmethod
    def _restore(cls, stored: bytes) -> Digest:
        """Decode trusted storage, never caller input.

        Returns
        -------
        Digest
            Original stored reference.
        """
        digest = object.__new__(cls)
        object.__setattr__(digest, "value", stored)
        return digest

    @classmethod
    def of(cls, identity: bytes) -> Digest:
        """Hash a canonical identity, for example Digest.of(b"preview").

        Returns
        -------
        Digest
            A stable reference to the input.
        """
        return cls(identity)


@dc.dataclass(frozen=True, slots=True)
class Environment:
    """A managed environment identity."""

    environment: Digest


@dc.dataclass(frozen=True, slots=True)
class Plan:
    """A canonical plan hash scoped to an environment."""

    plan: Digest
    environment: Digest


@dc.dataclass(frozen=True, slots=True)
class Job:
    """A submission identity linked to an environment and plan."""

    job: Digest
    plan: Digest
    environment: Digest


@dc.dataclass(frozen=True, slots=True)
class Step:
    """A job-owned step identity."""

    step: Digest
    job: Digest


@dc.dataclass(frozen=True, slots=True)
class Inventory:
    """A resource fingerprint and owning environment."""

    resource: Digest
    environment: Digest


@dc.dataclass(frozen=True, slots=True)
class Idempotency:
    """A scoped operation key and the original submission."""

    environment: Digest
    scope: Digest
    key: Digest
    job: Digest


class EventKind(enum.IntEnum):
    """Distinguish intent records from observed outcomes."""

    INTENT = 1
    OUTCOME = 2


@dc.dataclass(frozen=True, slots=True)
class Event:
    """An immutable event fingerprint linked to a step."""

    event: Digest
    step: Digest
    kind: EventKind


@dc.dataclass(frozen=True, slots=True)
class Artefact:
    """A content-addressed redacted evidence reference."""

    digest: Digest
    event: Digest


type Record = (
    Environment | Plan | Job | Step | Inventory | Idempotency | Event | Artefact
)
