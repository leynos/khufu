"""Coordinate one generated session key without rotation or adoption."""

import typing as typ

from khufu.domain.session_keys import require_receipt

if typ.TYPE_CHECKING:
    from khufu.domain.session_keys import Receipt, Scope
    from khufu.ports.session_keys import SessionWorker


def ensure_session(scope: Scope, worker: SessionWorker) -> Receipt:
    """Require the exact recorded generation before allowing a mount.

    Returns
    -------
    Receipt
        Identity of the freshly verified session credential.

    For example, a deleted Secret requires reconciliation before reuse.
    """
    expected = worker.inventory(scope)
    live = worker.observe(scope)
    if expected is None and live is None:
        expected = worker.create(scope)
        live = worker.observe(scope)
    return require_receipt(scope, expected, live)
