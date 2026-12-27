"""Outbound diagnostic contract for already redacted messages.

The application publishes safe records through DiagnosticSink. The
khufu.adapters.diagnostics.Diagnostics adapter supplies the stderr worker.
"""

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
