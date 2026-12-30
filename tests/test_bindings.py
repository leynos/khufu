"""Check binding URI components without exposing generated credentials."""

import dataclasses as dc
import json
import secrets
from urllib.parse import unquote_to_bytes, urlsplit

import hypothesis as hyp
import pytest
from hypothesis import strategies as st
from pytest_bdd import given, scenario, then, when

from khufu.application.bindings import refresh
from khufu.domain.bindings import Binding, Codec, Destination, Origin, SqlIdentity
from khufu.platform.cnpg import render_cnpg
from khufu.platform.fixtures import Target
from tests.platform_candidate import BUNDLE, candidate

HOST = "pg.local.svc"
ORIGIN = Origin("local", "app-pg-app", "first", "7")
DEST = Destination("local", "app", "DATABASE_URL", "worker")
SQL = SqlIdentity("app", "owner")
BINDING = Binding(ORIGIN, DEST, Codec.POSTGRES, HOST)


@pytest.mark.parametrize("codec", list(Codec))
@hyp.given(st.binary(min_size=1, max_size=100))
@hyp.example(bytes(range(256)))
def test_credentials(codec: Codec, credential: bytes) -> None:
    """Recover arbitrary binary credentials from independent URI parsing."""
    binding = dc.replace(BINDING, codec=codec)
    user = b"" if codec is Codec.REDIS else credential
    database = "" if codec is Codec.REDIS else SQL.database
    uri = binding.encode(user, credential, database)
    parsed = urlsplit(uri.decode("ascii"))
    assert parsed.hostname == HOST, "credential changed host"
    assert unquote_to_bytes(parsed.username or "") == user, "username drift"
    assert unquote_to_bytes(parsed.password or "") == credential, "password drift"
    assert not parsed.query, "query injection"
    assert not parsed.fragment, "fragment injection"


@pytest.mark.parametrize(
    ("app", "codec", "scheme"),
    [
        ("episodic", Codec.ASYNCPG, "postgresql+asyncpg"),
        ("ghillie", Codec.ASYNCPG, "postgresql+asyncpg"),
        ("corbusier", Codec.POSTGRES, "postgresql"),
    ],
)
def test_consumer_identity(app: str, codec: Codec, scheme: str) -> None:
    """Use the declared owner and database from the three contract witnesses."""
    identity = SqlIdentity(app, app)
    result = render_cnpg(candidate(), BUNDLE, Target(app, "local"), identity)
    bootstrap = json.loads(result.resource)["spec"]["bootstrap"]["initdb"]
    assert bootstrap == {"database": app, "owner": app}, "bootstrap changed"
    binding = dc.replace(BINDING, codec=codec, host=result.service)
    parsed = urlsplit(binding.encode(app.encode(), secrets.token_bytes(), app).decode())
    assert parsed.scheme == scheme, "driver selection changed"
    assert parsed.path == f"/{app}", "database changed"
    assert parsed.port == 5432, "wrong port"


def test_corbusier_cache() -> None:
    """The Corbusier helper expects an empty user and no path."""
    data = dc.replace(BINDING, codec=Codec.REDIS, host="cache.local.svc.cluster.local")
    parsed = urlsplit(data.encode(b"", secrets.token_bytes(), "").decode())
    assert parsed.scheme == "redis", "wrong client"
    assert parsed.port == 6379, "wrong cache port"
    assert not parsed.path, "unexpected database path"
    assert parsed.username is not None, "missing Redis username separator"
    assert not parsed.username, "unexpected ACL user"


@pytest.mark.parametrize(
    "host", ["bad/host", "a@b", "invalid", "a..svc", "a.local.svc:80"]
)
def test_invalid_host(host: str) -> None:
    """Require an in-cluster DNS name without URI delimiters."""
    with pytest.raises(ValueError, match="INVALID_BINDING"):
        dc.replace(BINDING, host=host)


@pytest.mark.parametrize(
    "name", ["postgres", "pg_service", "template0", "db/", "x" * 64]
)
def test_reserved_identity(name: str) -> None:
    """Reject privileged and malformed database identities."""
    with pytest.raises(ValueError, match="INVALID_SQL_IDENTITY"):
        SqlIdentity(name, name)


def test_wrong_shape() -> None:
    """Refuse absent credentials and mismatched codec components."""
    with pytest.raises(ValueError, match="INVALID_BINDING"):
        BINDING.encode(b"", secrets.token_bytes(), SQL.database)
    with pytest.raises(ValueError, match="INVALID_BINDING"):
        BINDING.encode(SQL.owner.encode(), b"", SQL.database)
    with pytest.raises(ValueError, match="INVALID_BINDING"):
        dc.replace(BINDING, codec=Codec.REDIS).encode(b"x", secrets.token_bytes(), "")


@dc.dataclass(slots=True)
class Worker:
    """Record effect order without retaining credentials."""

    events: list[str] = dc.field(default_factory=list)

    def read(self, source: Origin) -> tuple[bytes, bytes, str]:
        """Resolve pinned credentials only inside the active invocation.

        Returns
        -------
        tuple[bytes, bytes, str]
            Synthetic credentials for an application database.
        """
        self.events.append(source.uid)
        return SQL.owner.encode(), secrets.token_bytes(), SQL.database

    def write(self, destination: Destination, payload: bytes) -> None:
        """Check delivery without saving the credential."""
        assert payload.startswith(b"postgresql://"), "wrong payload"
        self.events.append(destination.key)

    def restart(self, destination: Destination) -> None:
        """Require restart of the bound workload."""
        self.events.append(destination.workload)


def test_refresh() -> None:
    """Repeated reads are unnecessary until a binding input changes."""
    worker = Worker()
    previous = refresh(None, BINDING, worker)
    assert previous == BINDING, "unexpected receipt"
    worker.events.clear()
    refresh(previous, BINDING, worker)
    assert not worker.events, "unchanged binding wrote data"
    updated = dc.replace(BINDING, source=dc.replace(ORIGIN, version="8"))
    refresh(previous, updated, worker)
    assert worker.events == ["first", DEST.key, DEST.workload], "rotation lost"


@scenario("features/bindings.feature", "Secret replacement")
def test_replacement() -> None:
    """Resource version equality cannot establish Secret identity."""


@given("an application bound to a previous Secret", target_fixture="previous")
def existing() -> Binding:
    """Observe a successful initial write.

    Returns
    -------
    Binding
        Receipt without credential material.
    """
    return refresh(None, BINDING, Worker())


@when("a new UID appears at the same version", target_fixture="events")
def replace_uid(previous: Binding) -> list[str]:
    """Repeat the binding after a Secret replacement.

    Returns
    -------
    list[str]
        Ordered delivery observations.
    """
    worker = Worker()
    updated = dc.replace(previous, source=dc.replace(ORIGIN, uid="second"))
    refresh(previous, updated, worker)
    return worker.events


@then("the worker writes and restarts the workload")
def restarted(events: list[str]) -> None:
    """Require a fresh read before publishing the replacement."""
    assert events == ["second", DEST.key, DEST.workload], "replacement ignored"


def test_missing_uid() -> None:
    """A missing UID cannot witness an observation."""
    with pytest.raises(ValueError, match="INVALID_BINDING"):
        dc.replace(ORIGIN, uid="")


def test_failed_restart() -> None:
    """Retry must repeat the write and restart before acknowledging rotation."""

    class Failed(Worker):
        """Simulate a workload refusing its rollout."""

        def restart(self, destination: Destination) -> None:
            """Refuse the rollout after the write.

            Raises
            ------
            InterruptedError
                When the workload is waiting for its replacement.
            """
            super().restart(destination)
            raise InterruptedError

    worker = Failed()
    with pytest.raises(InterruptedError):
        refresh(None, BINDING, worker)
    expected = ["first", DEST.key, DEST.workload]
    assert worker.events == expected, "interruption not reached"
    retry = Worker()
    receipt = refresh(None, BINDING, retry)
    assert retry.events == expected, "retry skipped restart"
    assert receipt == BINDING, "unexpected retry receipt"


def test_canary() -> None:
    """Reject credential retention in receipts or diagnostic representations."""
    marker = secrets.token_hex()

    class Canary(Worker):
        """Read an invocation-scoped credential marker."""

        def read(self, source: Origin) -> tuple[bytes, bytes, str]:
            """Generate an observable input only inside this example.

            Returns
            -------
            tuple[bytes, bytes, str]
                Synthetic credential material.
            """
            return SQL.owner.encode(), marker.encode(), SQL.database

        def write(self, destination: Destination, payload: bytes) -> None:
            """Require successful delivery of the marker."""
            delivered = marker.encode() in payload
            assert delivered, "marker not delivered"
            super().write(destination, payload)

    worker = Canary()
    receipt = refresh(None, BINDING, worker)
    retained = marker in repr((receipt, worker, dc.asdict(receipt)))
    assert not retained, "credential retained"
