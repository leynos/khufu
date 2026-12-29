"""Classify one public certificate without using ambient trust roots."""

import base64
import hashlib
import ssl

_LIMIT = 16 * 1024
_SEQUENCE = 0x30
_HEADER = 2
_LONG_FORM = 0x80


def _single_der(der: bytes) -> bool:
    """Check the definite minimal length of the outer DER sequence.

    Returns
    -------
    bool
        False for trailing data, even when the SSL decoder ignores it.
    """
    if len(der) < _HEADER or der[0] != _SEQUENCE:
        return False
    length = der[1]
    if length < _LONG_FORM:
        return length == len(der) - _HEADER
    width = length - _LONG_FORM
    if width not in {1, 2} or len(der) <= _HEADER + width:
        return False
    size = int.from_bytes(der[_HEADER : _HEADER + width])
    return (
        size >= _LONG_FORM and der[_HEADER] != 0 and size == len(der) - _HEADER - width
    )


def _classified(der: bytes) -> bool:
    """Check only the isolated store's classification.

    Returns
    -------
    bool
        For example, an ordinary leaf cannot satisfy the CA count.
    """
    store = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    if any(store.cert_store_stats().values()):
        return False
    store.load_verify_locations(cadata=der)
    return store.cert_store_stats() == {"x509": 1, "x509_ca": 1, "crl": 0}


def fingerprint(pem: bytes) -> str:
    """Hash the DER bytes of one canonical public CA certificate.

    Returns
    -------
    str
        Lowercase SHA-256 hexadecimal text.

    Raises
    ------
    ValueError
        For example, bundles and additional whitespace are refused.
    """
    try:
        if len(pem) <= _LIMIT:
            body = b"".join(pem.splitlines()[1:-1])
            der = base64.b64decode(body, validate=True)
            canonical = ssl.DER_cert_to_PEM_cert(der).encode("ascii")
            if all((canonical == pem, _single_der(der))) and _classified(der):
                return hashlib.sha256(der).hexdigest()
    except ValueError, ssl.SSLError:
        pass
    msg = "Invalid public certificate"
    raise ValueError(msg)
