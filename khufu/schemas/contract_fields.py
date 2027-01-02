"""Read closed TOML tables and retain safe JSON Pointers for diagnostics.

The contract decoder uses Table to validate individual fields. ContractError
maps invalid locations and allowed alternatives to khufu.schemas.envelope
failures without including the rejected values.
"""

import dataclasses as dc
import re
import typing as typ

from khufu.domain.contract import InvalidDeclarationError
from khufu.domain.contract import checkout_path as checkout_path
from khufu.domain.contract import container_path as container_path
from khufu.domain.contract import health_path as health_path
from khufu.schemas.envelope import Exit, Failure

if typ.TYPE_CHECKING:
    import collections.abc as cabc

    from khufu.domain.contract import UnavailableInputError


class ContractError(ValueError):
    """Expose only the invalid location and safe alternatives."""

    def __init__(self, pointer: str, allowed: tuple[str, ...] = ()) -> None:
        """Keep rejected values out of the exception and machine response."""
        # Split before unescaping to preserve slashes within a field name.
        field = tuple(
            part.replace("~1", "/").replace("~0", "~")
            for part in pointer.split("/")[1:]
        )
        self.reason = InvalidDeclarationError(field, allowed)
        super().__init__(str(self.reason))
        self.pointer = pointer

    @property
    def failure(self) -> Failure:
        """Construct a wire failure only when requested by a public caller.

        Returns
        -------
        Failure
            An invalid input diagnostic with the original field pointer.
        """
        return Failure(
            Exit.INVALID_INPUT,
            "INVALID_CONTRACT",
            str(self),
            field=self.pointer,
            allowed=self.reason.allowed,
        )


def location(parent: str, key: str) -> str:
    """Escape a single key before appending it to a pointer.

    Returns
    -------
    str
        For example, the key a/b becomes /a~1b at the document root.
    """
    return parent + "/" + key.replace("~", "~0").replace("/", "~1")


def reject_input(error: UnavailableInputError | InvalidDeclarationError) -> typ.Never:
    """Translate a discovery refusal at the public schema boundary.

    Raises
    ------
    ContractError
        For example, the first chart overlay maps to /chart/values/0.
    """
    pointer = ""
    for part in error.field:
        pointer = location(pointer, part)
    allowed = error.allowed if isinstance(error, InvalidDeclarationError) else ()
    raise ContractError(pointer, allowed) from None


def _text(raw: object, pointer: str) -> str:
    """Require non-empty text without control characters.

    Returns
    -------
    str
        The original spelling.

    Raises
    ------
    ContractError
        On an invalid value.
    """
    if not isinstance(raw, str) or not raw.strip():
        raise ContractError(pointer)
    if not raw.isprintable():
        raise ContractError(pointer)
    return raw


@dc.dataclass(frozen=True, slots=True)
class Table:
    """Retain a table's original location as parsing descends."""

    data: dict[str, object]
    pointer: str = ""
    forbidden: tuple[str, ...] = ()

    def at(self, key: str) -> str:
        """Locate a child field.

        Returns
        -------
        str
            For example, /image/context.
        """
        return location(self.pointer, key)

    def closed(self, *names: str) -> None:
        """Refuse undeclared options including infrastructure selection.

        Raises
        ------
        ContractError
            At a known forbidden field or the table enclosing an unknown key.
        """
        unknown = self.data.keys() - set(names)
        if unknown:
            # Emit schema constants only, never spelling supplied by the caller.
            for field in self.forbidden:
                if field in unknown:
                    raise ContractError(self.at(field), names)
            raise ContractError(self.pointer, names)

    def child(self, key: str, *, optional: bool = False) -> Table:
        """Descend into a required table or an optional empty table.

        Returns
        -------
        Table
            For example, the image section.

        Raises
        ------
        ContractError
            On a missing or invalid table.
        """
        raw = self.data.get(key, {} if optional else None)
        if not isinstance(raw, dict):
            raise ContractError(self.at(key))
        return Table(typ.cast("dict[str, object]", raw), self.at(key), self.forbidden)

    def text(self, key: str, pattern: str | None = None) -> str:
        """Read a string with an optional full-match constraint.

        Returns
        -------
        str
            An application name or other validated string.

        Raises
        ------
        ContractError
            On a malformed string.
        """
        value = _text(self.data.get(key), self.at(key))
        if pattern and not re.fullmatch(pattern, value):
            raise ContractError(self.at(key))
        return value

    def choice(self, key: str, choices: tuple[str, ...]) -> str:
        """Require one of the declared options.

        Returns
        -------
        str
            For example, the selected URI codec.

        Raises
        ------
        ContractError
            On an unknown selection.
        """
        value = self.text(key)
        if value not in choices:
            raise ContractError(self.at(key), choices)
        return value

    def path(self, key: str) -> str:
        """Validate a checkout-relative field.

        Returns
        -------
        str
            A relative path such as Dockerfile.

        Raises
        ------
        ContractError
            For absolute paths or parent traversal.
        """
        value = self.text(key)
        if not checkout_path(value):
            raise ContractError(self.at(key))
        return value

    def strings(
        self, key: str, validate: cabc.Callable[[str], bool]
    ) -> tuple[str, ...]:
        """Retain array order and report a failing element by index.

        Returns
        -------
        tuple[str, ...]
            For example, ordered chart values files.

        Raises
        ------
        ContractError
            For invalid elements or repeated values.
        """
        values = self.data.get(key, [])
        if not isinstance(values, list):
            raise ContractError(self.at(key))
        result: dict[str, None] = {}
        for index, raw in enumerate(values):
            pointer = location(self.at(key), str(index))
            value = _text(raw, pointer)
            if value in result or not validate(value):
                raise ContractError(pointer)
            result[value] = None
        return tuple(result)
