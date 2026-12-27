"""Outbound diagnostic contract for already redacted messages."""

import typing as typ


class DiagnosticSink(typ.Protocol):
    """Accept serialized observations without deciding application outcomes."""

    def emit(self, message: str) -> bool:
        """Queue a safe message.

        Returns
        -------
        bool
            Whether dispatch succeeded, without promising durable delivery.
        """
        ...
