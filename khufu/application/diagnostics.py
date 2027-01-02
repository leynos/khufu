"""Serialize safe application observations before crossing the diagnostic port.

Supply known credentials separately for free-form text. Do not rely on this
boundary to recognize unknown secrets in arbitrary process output.
"""

import base64
import dataclasses as dc
import json
import re
import typing as typ
import urllib.parse as urls

if typ.TYPE_CHECKING:
    import collections.abc as cabc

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


def _mask_escapes(text: str, form: str) -> str:
    """Find credential spans on an equal-length view and splice original text.

    Returns
    -------
    str
        Only matched ranges change, preserving unrelated escape spelling.
    """
    view = _normalize_escapes(text)
    target = _normalize_escapes(form)
    parts = []
    start = 0
    while (index := view.find(target, start)) != -1:
        parts.extend((text[start:index], _MASK))
        start = index + len(target)
    return "".join((*parts, text[start:]))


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
            result = _mask_escapes(result, form)
    if _contains_encoded(result, forms):
        result = _MASK
    # A replacement may recreate a credential inside the mask or at either
    # edge. Never join the remaining fragments into a new unchecked value.
    return "" if _unsafe_text(result, forms) else result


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


def _unsafe_text(text: str, forms: list[str]) -> bool:
    """Check completed text, including joins introduced by masking and JSON.

    Returns
    -------
    bool
        Whether a registered spelling would reappear in any supported view.
    """
    if not forms:
        return False
    views = (text, urls.unquote(text), urls.unquote_plus(text))
    if any(form in view for form in forms for view in views):
        return True
    normalized = tuple(_normalize_escapes(view) for view in views)
    return any(
        _normalize_escapes(form) in view for form in forms for view in normalized
    )


def _next_alias(
    name: str, number: int, reserved: set[str], forms: list[str]
) -> tuple[str, int]:
    """Skip occupied names independently of the unsafe candidate limit.

    Returns
    -------
    tuple[str, int]
        The safe alias and the next number for this name.

    Raises
    ------
    ValueError
        If every attempt would disclose a registered spelling.
    """
    for _ in range(64):
        while (alias := f"{name}#{number}") in reserved:
            number += 1
        number += 1
        if not _unsafe_text(alias, forms):
            return alias, number
    msg = "No safe diagnostic alias"
    raise ValueError(msg)


def _field_names(
    entries: list[tuple[str, bool, object]], forms: list[str]
) -> cabc.Iterator[str]:
    """Reserve literal keys and allocate aliases in encounter order.

    Yields
    ------
    str
        For example, two equal masked keys use the base and its #2 alias
        unless a literal field already owns one of those names.
    """
    reserved = {name for name, _, _ in entries}
    claimed = {name for name, literal, _ in entries if literal}
    numbers: dict[str, int] = {}
    for name, literal, _ in entries:
        if literal or name not in claimed:
            claimed.add(name)
            yield name
            continue
        alias, numbers[name] = _next_alias(name, numbers.get(name, 2), reserved, forms)
        reserved.add(alias)
        yield alias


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
    entries = []
    for key, child in items:
        if not isinstance(key, str):
            msg = "Expected string diagnostic keys"
            raise TypeError(msg)
        if not _sensitive(key):
            name = _text(key, forms)
            entries.append((name, name == key, child))
    return {
        name: _clean(child, forms)
        for name, (_, _, child) in zip(
            _field_names(entries, forms), entries, strict=True
        )
    }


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

    Raises
    ------
    ValueError
        If no safe alias exists or the JSON itself contains a registered spelling.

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
    rendered = json.dumps(record, allow_nan=False, separators=(",", ":"))
    if _unsafe_text(rendered, forms):
        msg = "Unsafe diagnostic record"
        raise ValueError(msg)
    return rendered
