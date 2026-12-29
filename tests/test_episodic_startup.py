"""Model interruption between pinned manifest creations and ownership recovery."""

import dataclasses as dc
import typing as typ
from unittest import mock

import pytest

from tests.episodic_startup import Claim, ConfirmedAbsent, Scope, Startup

if typ.TYPE_CHECKING:
    from pathlib import Path

_SCOPE = Scope("cluster", "ns-uid", "extraction-123")
_KINDS = ("Secret", "Service", "StatefulSet")


def _created(kind: str) -> Claim:
    """Return a synthetic API response for exactly one created object.

    Returns
    -------
    Claim
        Scoped identity for the requested resource.
    """
    return Claim(_SCOPE, kind, f"uid-{kind}")


def _first(path: Path) -> Startup:
    """Stop immediately after recording the Secret UID.

    Returns
    -------
    Startup
        Journal with exactly one completed resource.
    """
    run = Startup(path, _SCOPE)
    run.create("Secret", lambda: _created("Secret"))
    return run


@pytest.mark.parametrize("count", range(4))
def test_restart_after_prefix(tmp_path: Path, count: int) -> None:
    """Only completed writes authorize reverse-order removal after a restart."""
    path = tmp_path / "receipt.db"
    run = Startup(path, _SCOPE)
    for kind in _KINDS[:count]:
        run.create(kind, lambda kind=kind: _created(kind))
    resumed = Startup(path, _SCOPE)
    remove = mock.Mock(return_value=True)
    assert resumed.recover(_created, remove), "Known prefix not cleaned"
    assert remove.call_args_list == [
        mock.call(_created(kind)) for kind in reversed(_KINDS[:count])
    ], "Removed outside the proven prefix"
    assert Startup(path, _SCOPE).recover(_created, remove), "Cleanup not repeatable"
    assert remove.call_count == count, "Repeated deletion"


def test_unconfirmed_creation(tmp_path: Path) -> None:
    """A lost create response must never grant ownership from a name lookup."""
    path = tmp_path / "receipt.db"
    run = _first(path)
    with pytest.raises(InterruptedError):
        run.create("Service", mock.Mock(side_effect=InterruptedError))
    retry = Startup(path, _SCOPE)
    send = mock.Mock()
    with pytest.raises(ValueError, match="order"):
        retry.create("Service", send)
    send.assert_not_called()
    remove = mock.Mock(return_value=True)
    assert not retry.recover(_created, remove), "Uncertain creation forgotten"
    remove.assert_called_once_with(_created("Secret"))
    absent = mock.Mock(return_value=ConfirmedAbsent(_SCOPE, "Service"))
    assert not retry.recover(absent, remove), "Forgot uncertain creation"
    absent.assert_not_called()
    assert remove.call_count == 1, "Deleted unconfirmed creation"


@pytest.mark.parametrize("field", ["cluster", "namespace_uid", "owner", "uid", "kind"])
def test_foreign_object(tmp_path: Path, field: str) -> None:
    """Reject replacement even if the remaining identifiers match."""
    path = tmp_path / "receipt.db"
    run = Startup(path, _SCOPE)
    item = _created("Secret")
    run.create(item.kind, lambda: item)
    if field in {"uid", "kind"}:
        other = dc.replace(item, **{field: "foreign"})
    else:
        other = dc.replace(item, scope=dc.replace(_SCOPE, **{field: "foreign"}))
    remove = mock.Mock()
    assert not Startup(path, _SCOPE).recover(lambda _: other, remove), "Drift ignored"
    remove.assert_not_called()


def test_interrupted_removal(tmp_path: Path) -> None:
    """A retry needs a new exact identity observation before issuing a deletion."""
    path = tmp_path / "receipt.db"
    run = _first(path)
    remove = mock.Mock(side_effect=[InterruptedError, True])
    with pytest.raises(InterruptedError):
        run.recover(_created, remove)
    assert not Startup(path, _SCOPE).recover(lambda _: None, remove), "Missing proof"
    remove.assert_called_once_with(_created("Secret"))
    assert Startup(path, _SCOPE).recover(_created, remove), "Retry failed"


def test_complete_receipt(tmp_path: Path) -> None:
    """Only three acknowledgements allow the application lifecycle to start."""
    path = tmp_path / "receipt.db"
    run = Startup(path, _SCOPE)
    for kind in _KINDS:
        with pytest.raises(ValueError, match="Incomplete bootstrap"):
            run.ownership()
        run.create(kind, lambda kind=kind: _created(kind))
    receipt = Startup(path, _SCOPE).ownership()
    assert receipt.complete(), "Incomplete ownership"
    assert receipt.secret_uid == _created("Secret").uid, "Lost Secret identity"
    assert receipt.service_uid == "uid-Service", "Lost Service identity"
    assert receipt.workload_uid == "uid-StatefulSet", "Lost workload identity"
    with pytest.raises(ValueError, match="Wrong extraction identity"):
        Startup(path, dc.replace(_SCOPE, namespace_uid="replaced"))


@pytest.mark.parametrize("uid", ["", "ns-uid"])
def test_invalid_receipt(tmp_path: Path, uid: str) -> None:
    """An invalid create response leaves intent but no deletion authority."""
    path = tmp_path / "receipt.db"
    run = Startup(path, _SCOPE)
    with pytest.raises(ValueError, match=r"Invalid creation|Reused namespace"):
        run.create("Secret", lambda: Claim(_SCOPE, "Secret", uid))
    remove = mock.Mock()
    assert not Startup(path, _SCOPE).recover(_created, remove), "Forgot failed creation"
    remove.assert_not_called()


def test_deletion_before_lost_reply(tmp_path: Path) -> None:
    """Reconcile a committed deletion after a restart without replaying it."""
    path = tmp_path / "receipt.db"
    run = _first(path)
    live = {"Secret": _created("Secret")}

    def delete(claim: Claim) -> bool:
        """Lose the response after the exact UID has been removed.

        Raises
        ------
        InterruptedError
            The journal never saw a success acknowledgement.
        """
        assert live.pop(claim.kind) == claim, "Wrong deletion"
        raise InterruptedError

    with pytest.raises(InterruptedError):
        run.recover(live.get, delete)
    assert not live, "Effect did not complete"
    retry = mock.Mock()
    assert not Startup(path, _SCOPE).recover(live.get, retry), (
        "Treated unknown as absent"
    )
    seen = mock.Mock(return_value=ConfirmedAbsent(_SCOPE, "Secret"))
    assert Startup(path, _SCOPE).recover(seen, retry), "Lost deletion"
    seen.assert_called_once_with("Secret")
    assert Startup(path, _SCOPE).recover(live.get, retry), "Lost durable removal"
    retry.assert_not_called()


@pytest.mark.parametrize("field", ["cluster", "namespace_uid", "owner", "kind"])
def test_unrelated_absence(tmp_path: Path, field: str) -> None:
    """A negative lookup in another scope cannot discharge this receipt."""
    run = _first(tmp_path / "receipt.db")
    absent = ConfirmedAbsent(_SCOPE, "Secret")
    if field == "kind":
        absent = dc.replace(absent, kind="Service")
    else:
        absent = dc.replace(absent, scope=dc.replace(_SCOPE, **{field: "other"}))
    remove = mock.Mock()
    assert not run.recover(lambda _: absent, remove), "Ignored query drift"
    remove.assert_not_called()
