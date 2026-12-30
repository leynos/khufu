"""Pod-local Episodic smoke witness for a disposable validation environment."""

import contextlib
import http.client
import json
import os
import sys
import uuid

_PORT = 8080
_LIMIT = 1 << 20
_ROUTE = "/v1/series-profiles"


def _request(path: str, bearer: str = "", body: bytes | None = None) -> bytes:
    """Read one bounded response without following redirects.

    Returns
    -------
    bytes
        For example, the list response for a successful authenticated GET.

    Raises
    ------
    ValueError
        On an unexpected status or oversized response.
    """
    headers = {"Authorization": f"Bearer {bearer}"} if bearer else {}
    if body is not None:
        headers.update({
            "Idempotency-Key": str(uuid.uuid4()),
            "Content-Type": "application/json",
        })
    with contextlib.closing(
        http.client.HTTPConnection("127.0.0.1", _PORT, timeout=10)
    ) as client:
        client.request("GET" if body is None else "POST", path, body, headers)
        with client.getresponse() as response:
            if response.status != (200 if body is None else 201):
                message = "unexpected status"
                raise ValueError(message)
            result = response.read(_LIMIT + 1)
            if len(result) > _LIMIT:
                message = "oversized response"
                raise ValueError(message)
            return result


def _create(bearer: str) -> str:
    """Create one disposable series using the source intake API.

    Returns
    -------
    str
        For example, the newly assigned profile UUID.

    Raises
    ------
    TypeError
        On missing or non-text identifiers.
    """
    body = json.dumps({
        "slug": f"khufu-preview-{uuid.uuid4()}",
        "title": "Khufu preview",
        "description": "Disposable series profile.",
        "configuration": {"tone": "clear"},
        "guardrails": {"instruction": "Keep claims sourced."},
        "actor": "khufu-preview@example.com",
        "note": "Initial profile",
    }).encode()
    created = json.loads(_request(_ROUTE, bearer, body))
    if not isinstance(created, dict) or not isinstance(created.get("id"), str):
        message = "missing profile identifier"
        raise TypeError(message)
    return created["id"]


def observe(profile: str | None) -> str:
    """Verify the same public profile on cold and warm runs.

    Returns
    -------
    str
        For example, observe(None) creates and returns a profile UUID.

    Raises
    ------
    ValueError
        On invalid credentials, identifiers or absent records.
    """
    bearer = os.environ.get("API_AUTHORIZATION_BEARER_TOKEN", "")
    if not bearer.strip():
        message = "missing pod credential"
        raise ValueError(message)
    _request("/health/live")
    _request("/health/ready")
    if profile is None:
        profile = _create(bearer)
    if str(uuid.UUID(profile)) != profile:
        message = "invalid identifier"
        raise ValueError(message)
    collection = json.loads(_request(_ROUTE, bearer))
    items = collection.get("items") if isinstance(collection, dict) else None
    if not isinstance(items, list) or not any(
        isinstance(item, dict) and item.get("id") == profile for item in items
    ):
        message = "missing profile"
        raise ValueError(message)
    detail = json.loads(_request(f"{_ROUTE}/{profile}", bearer))
    if not isinstance(detail, dict) or detail.get("id") != profile:
        message = "wrong profile"
        raise ValueError(message)
    return profile


if __name__ == "__main__":
    args = sys.argv[1:]
    if len(args) > 1:
        message = "Expected at most one profile identifier"
        raise SystemExit(message)
    try:
        print(observe(args[0] if args else None))
    except TypeError, ValueError, OSError, RecursionError, http.client.HTTPException:
        message = "Episodic operation failed"
        raise SystemExit(message) from None
