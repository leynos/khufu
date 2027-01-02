"""Common conflicting host setup for explicit command targets."""

import typing as typ

if typ.TYPE_CHECKING:
    import pytest


def conflict_with_target[T](monkeypatch: pytest.MonkeyPatch, target: T) -> T:
    """Supply a conflicting ambient kubeconfig.

    Returns
    -------
    T
        The explicit target alongside its conflicting host setting.
    """
    monkeypatch.setenv("KUBECONFIG", "/ambient/config")
    return target
