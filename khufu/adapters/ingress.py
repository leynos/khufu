"""Check an explicitly selected HTTP route on an owned Traefik forward."""

import re
from http.client import HTTPConnection, HTTPException

from khufu.domain.ingress import hosts


def probe(host: str, port: int, path: str) -> bool:
    """Read only the response status without proxies or redirect handling.

    Returns
    -------
    bool
        True for a successful response, for example 204 from /ready.

    Raises
    ------
    ValueError
        An unexpected port, hostname or request target cannot be probed.
    """
    app, _, suffix = host.partition(".")
    scope = suffix.removesuffix(".test").replace(".", "")
    if type(port) is not int or port not in range(1024, 65536):
        msg = "Invalid ingress port"
        raise ValueError(msg)
    if not re.fullmatch(r"/(?:[a-zA-Z0-9._~-]+/)*[a-zA-Z0-9._~-]*", path) or (
        host,
    ) != hosts(scope, (app,)):
        msg = "Invalid ingress probe"
        raise ValueError(msg)
    connection = HTTPConnection("127.0.0.1", port, timeout=3)
    try:
        connection.request("GET", path, headers={"Host": host})
        with connection.getresponse() as response:
            return response.status in range(200, 300)
    except OSError, HTTPException:
        return False
    finally:
        connection.close()
