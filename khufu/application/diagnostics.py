"""Serialize safe application observations before crossing the diagnostic port.

Supply known credentials separately for free-form text. Do not rely on this
boundary to recognize unknown secrets in arbitrary process output.
"""

import base64
import contextlib
import dataclasses as dc
import json
import re
import typing as typ
import urllib.parse as urls

if typ.TYPE_CHECKING:
    import collections.abc as cabc

    from khufu.ports.diagnostics import DiagnosticSink

_SENSITIVE = (
    "token",
    "password",
    "credential",
    "credentials",
    "secret",
    "authorization",
    "clientcertificate",
    "clientcertificatedata",
    "clientkey",
    "clientkeydata",
    "certificateauthoritydata",
    "apikey",
    "accesskey",
    "privatekey",
    "privatekeydata",
    "passwordhash",
    "passphrase",
    "sessionkey",
    "secretkey",
    "secretkeydata",
    "databaseurl",
    "valkeyurl",
)
_URL = re.compile(r"\b[a-zA-Z][a-zA-Z0-9+.-]*://[^\s]+")
_MASK = "[redacted]"


@dc.dataclass(frozen=True, slots=True, repr=False)
class Event:
    """A message and JSON-compatible fields awaiting redaction.

    Examples
    --------
    >>> Event("checked", {"step": "readiness"}).message
    'checked'
    """

    message: str
    fields: dict[str, object]


def _sensitive(key: str) -> bool:
    """Recognize common manifest keys despite case and separator differences.

    Returns
    -------
    bool
        Whether to omit the entire field.
    """
    normalized = re.sub(r"[^a-z0-9]", "", key.casefold())
    return normalized in {"data", "stringdata"} or normalized.endswith(_SENSITIVE)


def _forms(credentials: tuple[str, ...]) -> list[str]:
    """Collect known spellings longest first to avoid partial substitutions.

    Returns
    -------
    list[str]
        Non-empty credential forms.
    """
    forms = set()
    for value in credentials:
        if value:
            encoded = base64.b64encode(value.encode()).decode("ascii")
            forms.update((
                value,
                urls.quote(value, safe=""),
                urls.quote_plus(value),
                encoded,
            ))
    return sorted(forms, key=len, reverse=True)


def _normalize_escapes(text: str) -> str:
    """Fold hex digits only, keeping credential characters case-sensitive.

    Returns
    -------
    str
        Text with uppercase percent escapes.
    """
    return re.sub(r"%[a-fA-F0-9]{2}", lambda match: match[0].upper(), text)


def _text(value: str, forms: list[str]) -> str:
    """Mask URLs conservatively, including credentials in query strings.

    Returns
    -------
    str
        Sanitized text.
    """
    result = _URL.sub(_MASK, value)
    for form in forms:
        result = result.replace(form, _MASK)
        if "%" in form:
            normalized = _normalize_escapes(result)
            canonical = _normalize_escapes(form)
            if canonical in normalized:
                result = normalized.replace(canonical, _MASK)
    return _MASK if _contains_encoded(result, forms) else result


def _contains_encoded(result: str, forms: list[str]) -> bool:
    """Check decoded views without releasing decoded credential material.

    Returns
    -------
    bool
        Whether a credential remains under mixed percent quoting.
    """
    if "%" not in result:
        return False
    decoded = (urls.unquote(result), urls.unquote_plus(result))
    return any(form in text for text in decoded for form in forms)


def _fields(
    items: cabc.Iterable[tuple[object, object]], forms: list[str]
) -> dict[str, object]:
    """Omit sensitive subtrees before inspecting their contents.

    Returns
    -------
    dict[str, object]
        Safe fields.

    Raises
    ------
    TypeError
        For non-string keys.
    """
    clean = {}
    for key, child in items:
        if not isinstance(key, str):
            msg = "Expected string diagnostic keys"
            raise TypeError(msg)
        if not _sensitive(key):
            clean[_text(key, forms)] = _clean(child, forms)
    return clean


def _clean(value: object, forms: list[str]) -> object:
    """Rebuild a JSON tree without stringifying unknown objects.

    Returns
    -------
    object
        An independent sanitized value.

    Raises
    ------
    TypeError
        For unsupported keys or values.
    """
    match value:
        case str():
            return _text(value, forms)
        case {"name": str() as name} if _sensitive(name):
            return {}
        case dict():
            return _fields(value.items(), forms)
        case list():
            return [_clean(child, forms) for child in value]
        case None | bool() | float() | int():
            return value
    msg = "Expected a JSON diagnostic value"
    raise TypeError(msg)


def serialize(event: Event, credentials: tuple[str, ...] = ()) -> str:
    """Produce the only representation passed to diagnostic handlers.

    Returns
    -------
    str
        JSON without credential fields or known credential spellings.

    Examples
    --------
    >>> serialize(Event("ok", {"token": "hidden"}))
    '{"message":"ok","fields":{}}'
    """
    forms = _forms(credentials)
    record = {
        "message": _text(event.message, forms),
        "fields": _clean(event.fields, forms),
    }
    return json.dumps(record, allow_nan=False, separators=(",", ":"))


def observe[T](
    outcome: T, event: Event, sink: DiagnosticSink, *, credentials: tuple[str, ...] = ()
) -> T:
    """Publish a best-effort diagnostic without replacing the original result.

    Returns
    -------
    T
        The same outcome regardless of logging availability.

    Examples
    --------
    >>> class Offline:
    ...     def emit(self, message: str) -> bool:
    ...         return False
    >>> observe(False, Event("failed", {}), Offline())
    False
    """
    # Never stringify a diagnostic failure. Interrupts still reach the caller.
    with contextlib.suppress(Exception):
        sink.emit(serialize(event, credentials))
    return outcome
