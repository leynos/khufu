"""Refresh a binding only when the observed source or target changes."""

import typing as typ

if typ.TYPE_CHECKING:
    from khufu.domain.bindings import Binding
    from khufu.ports.bindings import BindingWriter


def refresh(
    previous: Binding | None, current: Binding, worker: BindingWriter
) -> Binding:
    """Write from fresh, pinned credentials before acknowledging a revision.

    For example, a replacement UID with an unchanged version still requires
    delivery. A restart failure leaves the prior receipt in force for retry.

    Returns
    -------
    Binding
        Metadata suitable for recording after successful reconciliation.
    """
    if previous != current:
        worker.write(current.destination, current.encode(*worker.read(current.source)))
        worker.restart(current.destination)
    return current
