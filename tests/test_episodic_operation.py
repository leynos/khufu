"""Exercise the pod witness against a loopback HTTP boundary."""

import http.server
import json
import threading
import typing as typ
import uuid

import pytest

from tests import episodic_operation as operation

if typ.TYPE_CHECKING:
    import collections.abc as cabc

_ROUTE = "/v1/series-profiles"
_ID = str(uuid.uuid4())


@pytest.fixture
def preview(
    monkeypatch: pytest.MonkeyPatch, request: pytest.FixtureRequest
) -> cabc.Iterator[list[str]]:
    """Record requests and reject any incorrect use of the pod credential.

    Yields
    ------
    list[str]
        Request methods and paths only.
    """
    key = uuid.uuid4().hex
    calls: list[str] = []
    fault = getattr(request, "param", None)

    class Handler(http.server.BaseHTTPRequestHandler):
        """Respond with the series identifier only on authenticated requests."""

        def read_profile(self) -> None:
            """Handle health, collection and single-profile reads."""
            if self.path.startswith("/health/"):
                self.reply(200, {})
            elif self.path == _ROUTE:
                self.reply(200, {"items": [{"id": _ID}]})
            else:
                self.reply(200, {"id": _ID})

        def create_profile(self) -> None:
            """Refuse a write without application and replay identities."""
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            if self.headers.get("Idempotency-Key") and body.get("slug"):
                self.reply(201, {"id": _ID})
            else:
                self.reply(400, {})

        def reply(self, status: int, payload: object) -> None:
            """Report only route observations to the test."""
            calls.append(f"{self.command} {self.path}")
            auth = self.headers.get("Authorization")
            expected = f"Bearer {key}" if self.path.startswith(_ROUTE) else None
            if self.command == "POST" and fault:
                status, body = fault
            else:
                body = json.dumps(payload).encode()
            self.send_response(status if auth == expected else 401)
            self.end_headers()
            self.wfile.write(body)

    # BaseHTTPRequestHandler resolves verbs by name at request time.
    monkeypatch.setattr(Handler, "do_GET", Handler.read_profile, raising=False)
    monkeypatch.setattr(Handler, "do_POST", Handler.create_profile, raising=False)
    monkeypatch.setenv("API_AUTHORIZATION_BEARER_TOKEN", key)
    with http.server.HTTPServer(("127.0.0.1", 0), Handler) as server:
        monkeypatch.setattr(operation, "_PORT", server.server_port)
        worker = threading.Thread(target=server.serve_forever, args=(0.01,))
        worker.start()
        try:
            yield calls
        finally:
            server.shutdown()
            worker.join()


def test_reconcile(preview: list[str]) -> None:
    """The warm observation must find the original without another write."""
    profile = operation.observe(None)
    assert profile == _ID, "Missing created profile"
    assert operation.observe(profile) == profile, "Lost profile"
    health = ["GET /health/live", "GET /health/ready"]
    reads = [f"GET {_ROUTE}", f"GET {_ROUTE}/{profile}"]
    assert preview == [*health, f"POST {_ROUTE}", *reads, *health, *reads], (
        "Unexpected preview sequence"
    )


def test_other_profile(preview: list[str]) -> None:
    """A healthy API with a different stored profile fails the witness."""
    with pytest.raises(ValueError, match="missing"):
        operation.observe(str(uuid.uuid4()))
    assert preview[-1] == f"GET {_ROUTE}", "Missing list check"


@pytest.mark.parametrize(
    "preview",
    [
        (500, b"private"),
        (302, b"private"),
        (201, b"{"),
        (201, b"{}"),
        (201, b" " * (1 << 20) + json.dumps({"id": _ID}).encode()),
    ],
    indirect=True,
    ids=["database", "redirect", "malformed", "absent", "oversize"],
)
def test_rejected_create(preview: list[str]) -> None:
    """Health checks cannot mask a failed or unusable write."""
    with pytest.raises((TypeError, ValueError)) as caught:
        operation.observe(None)
    assert "private" not in str(caught.value), "Response leaked"
    assert preview == ["GET /health/live", "GET /health/ready", f"POST {_ROUTE}"], (
        "Missing create attempt or unexpected subsequent request"
    )


@pytest.mark.parametrize("profile", [None, _ID], ids=["cold", "warm"])
def test_missing_credential(
    preview: list[str], monkeypatch: pytest.MonkeyPatch, profile: str | None
) -> None:
    """A missing credential must not issue an unauthenticated request."""
    monkeypatch.delenv("API_AUTHORIZATION_BEARER_TOKEN")
    with pytest.raises(ValueError, match="missing"):
        operation.observe(profile)
    assert not preview, "Reached the application without a credential"
