"""Private, explicitly closed femtologging sink for safe application messages.

Use only when a diagnostic stream is appropriate. A caller owns the instance
and serializes calls to emit and close. No global logger is configured.
"""

import contextlib
import typing as typ

import femtologging as femto

if typ.TYPE_CHECKING:
    import collections.abc as cabc


def _attempt(operation: cabc.Callable[[], object]) -> bool:
    """Contain worker exceptions without printing their potentially unsafe text.

    Returns
    -------
    bool
        Whether the operation returned normally.
    """
    with contextlib.suppress(Exception):
        operation()
        return True
    return False


class _Stream:
    """Contain handler exceptions before the worker prints a Python traceback."""

    def __init__(self) -> None:
        """Open an independent stderr stream."""
        self.handler = femto.FemtoStreamHandler.stderr()
        self.failed = False

    def handle(self, logger: str, level: str, message: str) -> None:
        """Forward safe messages and record a write failure without recursion."""
        if not _attempt(lambda: self.handler.handle(logger, level, message)):
            self.failed = True

    def flush(self) -> bool:
        """Drain the owned stream.

        Returns
        -------
        bool
            Whether every observed write and flush succeeded.
        """
        flushed = False
        with contextlib.suppress(Exception):
            flushed = self.handler.flush()
        self.failed = self.failed or not flushed
        return not self.failed


class Diagnostics:
    """Own one logger and its stderr worker.

    Construction never raises for a failed setup, because diagnostics must not
    replace a command's outcome. Check ``available`` to detect the failure.

    Examples
    --------
    >>> diagnostics = Diagnostics()
    >>> diagnostics.available
    True
    >>> diagnostics.close()
    True
    """

    def __init__(self) -> None:
        """Attach a private handler and expose setup failure as unavailable."""
        self._closed = False
        self._healthy = False
        self._stream: _Stream | None = None
        self._logger: femto.FemtoLogger | None = None
        with contextlib.suppress(Exception):
            self._logger = femto.FemtoLogger("khufu")
            self._logger.set_propagate(False)
            self._stream = _Stream()
            self._logger.add_handler(self._stream)
            self._healthy = True
        if not self._healthy:
            self.close()

    @property
    def available(self) -> bool:
        """Whether the sink is open and no failure has been observed.

        This is a snapshot. The worker can still fail after it is read, so a
        true value does not guarantee delivery.
        """
        failed = self._stream is None or self._stream.failed
        return self._healthy and not (self._closed or failed)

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
        if self._logger is None or not self.available:
            return False
        self._healthy = False
        with contextlib.suppress(Exception):
            self._logger.info(message)
            self._healthy = self._logger.get_dropped() == 0
        return self._healthy

    def _drain(self) -> bool:
        """Detach only after waiting for the worker's flush marker.

        Returns
        -------
        bool
            Whether the flush completed and the handler was detached.
        """
        if self._logger is None:
            return False
        flushed = False
        try:
            with contextlib.suppress(Exception):
                flushed = self._logger.flush_handlers()
        finally:
            detached = _attempt(self._logger.clear_handlers)
        return flushed and detached

    def _close_stream(self) -> bool:
        """Close the owned stream after the worker stops using it.

        Returns
        -------
        bool
            Whether the stream closed and no write or flush failed.
        """
        if self._stream is None:
            return False
        return _attempt(self._stream.handler.close) and not self._stream.failed

    def close(self) -> bool:
        """Flush and close once, preserving any observed failure.

        The stream is closed even if an interrupt stops the flush. The interrupt
        still reaches the caller, and later calls report the failure.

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
        # An interrupt leaves the sink unhealthy, so a later close reports it.
        healthy, self._healthy = self._healthy, False
        try:
            drained = self._drain()
        finally:
            closed = self._close_stream()
        self._healthy = healthy and drained and closed
        return self._healthy
