"""Define credential-free binding receipts and ephemeral URI encoding."""

import dataclasses as dc
import enum
import re
from urllib.parse import quote_from_bytes

_LABEL = r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?"
_SERVICE = re.compile(rf"{_LABEL}\.{_LABEL}\.svc(?:\.cluster\.local)?")
_SQL = re.compile(r"[a-z_][a-z0-9_]{0,62}")
_INVALID = "INVALID_BINDING"


class Codec(enum.StrEnum):
    """Select a client protocol independently of the server implementation."""

    POSTGRES = "postgresql-uri"
    ASYNCPG = "postgresql-asyncpg-uri"
    REDIS = "redis-uri"


@dc.dataclass(frozen=True, slots=True)
class SqlIdentity:
    """Bind the application database and unprivileged owner."""

    database: str
    owner: str

    def __post_init__(self) -> None:
        """Reject reserved identities, for example the postgres role.

        Raises
        ------
        ValueError
            When either name is invalid or reserved.
        """
        for name in (self.database, self.owner):
            reserved = name.startswith("pg_") or name in {
                "postgres",
                "template0",
                "template1",
            }
            if reserved or not _SQL.fullmatch(name):
                msg = "INVALID_SQL_IDENTITY"
                raise ValueError(msg)


@dc.dataclass(frozen=True, slots=True)
class Origin:
    """Identify an application Secret at one opaque revision."""

    namespace: str
    name: str
    uid: str
    version: str

    def __post_init__(self) -> None:
        """Require complete provenance, including the UID after recreation.

        Raises
        ------
        ValueError
            When metadata is incomplete.
        """
        if not all((self.namespace, self.name, self.uid, self.version)):
            raise ValueError(_INVALID)


@dc.dataclass(frozen=True, slots=True)
class Destination:
    """Identify the application Secret field and consuming workload."""

    namespace: str
    name: str
    key: str
    workload: str


@dc.dataclass(frozen=True, slots=True)
class Binding:
    """Retain only metadata needed to determine whether to refresh."""

    source: Origin
    destination: Destination
    codec: Codec
    host: str

    def __post_init__(self) -> None:
        """Reject malformed service coordinates, for example a URI userinfo field.

        Raises
        ------
        ValueError
            For unsupported codec or invalid in-cluster hostname.
        """
        if not isinstance(self.codec, Codec) or not _SERVICE.fullmatch(self.host):
            raise ValueError(_INVALID)

    def encode(self, user: bytes, password: bytes, database: str) -> bytes:
        """Construct only the payload for an immediate protected write.

        For example, a slash within a credential becomes %2F.

        Returns
        -------
        bytes
            ASCII URI bytes containing sensitive material.

        Raises
        ------
        ValueError
            For missing credentials or an incompatible component.
        """
        if not password:
            raise ValueError(_INVALID)
        secret = quote_from_bytes(password, safe="")
        if self.codec is Codec.REDIS:
            if any((user, database)):
                raise ValueError(_INVALID)
            return f"redis://:{secret}@{self.host}:6379".encode()
        if not all((user, _SQL.fullmatch(database))):
            raise ValueError(_INVALID)
        scheme = "postgresql+asyncpg" if self.codec is Codec.ASYNCPG else "postgresql"
        login = quote_from_bytes(user, safe="")
        return f"{scheme}://{login}:{secret}@{self.host}:5432/{database}".encode()
