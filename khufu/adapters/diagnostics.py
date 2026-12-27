"""Private, explicitly closed femtologging sink for safe application messages.

Use only when a diagnostic stream is appropriate. A caller owns the instance
and serializes calls to emit and close. No global logger is configured.
"""

import femtologging as femto

_FAILURES = (OSError, RuntimeError, TypeError, ValueError)


class _Stream:
    """Contain handler exceptions before the worker prints a Python traceback."""

    def __init__(self) -> None:
        """Open an independent stderr stream."""
        self.handler = femto.FemtoStreamHandler.stderr()
        self.failed = False

    def handle(self, logger: str, level: str, message: str) -> None:
        """Forward safe messages and record a write failure without recursion."""
        try:
            self.handler.handle(logger, level, message)
        except _FAILURES:
            self.failed = True

    def flush(self) -> bool:
        """Drain the owned stream.

        Returns
        -------
        bool
            Whether every observed write and flush succeeded.
        """
        try:
            if not self.handler.flush():
                self.failed = True
        except _FAILURES:
            self.failed = True
        return not self.failed


class Diagnostics:
    """Own one logger and its stderr worker.

    Examples
    --------
    >>> Diagnostics().close()
    True
    """

    def __init__(self) -> None:
        """Attach a private handler and remember setup failures."""
        self._closed = False
        self._healthy = False
        self._stream: _Stream | None = None
        self._logger: femto.FemtoLogger | None = None
        try:
            self._logger = femto.FemtoLogger("khufu")
            self._logger.set_propagate(False)
            self._stream = _Stream()
            self._logger.add_handler(self._stream)
            self._healthy = True
        except _FAILURES:
            self.close()

    def emit(self, message: str) -> bool:
        """Enqueue a previously sanitized message.

        Returns
        -------
        bool
            False if unavailable or a drop was detected.

        Examples
        --------
        >>> diagnostics = Diagnostics()
        >>> diagnostics.emit("checked")
        True
        >>> diagnostics.close()
        True
        """
        if self._closed or not self._healthy:
            return False
        if self._logger is None:
            return False
        try:
            self._logger.info(message)
            self._healthy = self._logger.get_dropped() == 0
        except _FAILURES:
            self._healthy = False
        return self._healthy

    def _drain(self) -> None:
        """Detach only after waiting for the worker's flush marker."""
        if self._logger is None:
            return
        try:
            if not self._logger.flush_handlers():
                self._healthy = False
        finally:
            self._logger.clear_handlers()

    def close(self) -> bool:
        """Flush and close once, preserving any observed failure.

        Returns
        -------
        bool
            Whether the diagnostic pipeline remained healthy.

        Examples
        --------
        >>> Diagnostics().close()
        True
        """
        if self._closed:
            return self._healthy
        self._closed = True
        try:
            self._drain()
        except _FAILURES:
            self._healthy = False
        if self._stream is not None:
            try:
                self._stream.handler.close()
            except _FAILURES:
                self._healthy = False
            self._healthy = self._healthy and not self._stream.failed
        return self._healthy
