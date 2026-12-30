"""Verify environment admission separately from authenticated worker execution."""

import dataclasses as dc
import itertools
from pathlib import Path

import pytest
from pytest_bdd import given, scenarios, then, when

from khufu.adapters.ledger import ledger
from khufu.application.submission import submit
from khufu.domain.environment_requests import (
    Action,
    Admission,
    Denied,
    Preview,
    prepare,
)
from khufu.domain.ledger import Digest
from khufu.domain.submission import Receipt, Refusal, Request
from tests.submission_fixture import ENV, MANAGER, REQUEST, seed, snapshot

type Snapshot = tuple[Path, tuple[str, ...]]
scenarios("features/environment_requests.feature")
_TARGET = Digest.of(b"authenticated target")
_DELETE = Admission(
    action=Action.DELETE,
    plan=REQUEST.plan,
    recorded=_TARGET,
    observed=_TARGET,
    owner=ENV,
    permitted=True,
)
_FLAGS = tuple(itertools.product((False, True), repeat=5))


@given("a registered environment plan", target_fixture="state")
def registered(tmp_path: Path) -> Snapshot:
    """Capture a complete independent database snapshot.

    Returns
    -------
    tuple
        State directory and rows before admission.
    """
    with ledger(tmp_path) as store:
        seed(store)
    return tmp_path, snapshot(tmp_path)


@when("deletion is previewed", target_fixture="decision")
def preview_delete() -> Preview | Denied | Request:
    """Preview a destructive plan without consent.

    Returns
    -------
    Preview | Denied | Request
        The actual admission result.
    """
    return prepare(_DELETE, REQUEST.key, dry_run=True)


def _assert_unchanged(state: Snapshot) -> None:
    """Require the independent ledger snapshot to remain identical."""
    directory, before = state
    assert snapshot(directory) == before, "Admission modified persisted history"


@then("volume loss is disclosed without submitting a job")
def disclosed(decision: object, state: Snapshot) -> None:
    """No executable request may escape a dry run."""
    expected = Preview(Action.DELETE, REQUEST.plan, loses_volumes=True)
    assert decision == expected, "Missing consequence"
    _assert_unchanged(state)


@when("forced deletion targets a replacement", target_fixture="decision")
def replaced() -> Preview | Denied | Request:
    """Simulate a cluster replacement under an unchanged display name.

    Returns
    -------
    Preview | Denied | Request
        The actual admission result.
    """
    target = dc.replace(_DELETE, observed=Digest.of(b"replacement"))
    return prepare(dc.replace(target, force=True, allow_data_loss=True), REQUEST.key)


@then("admission refuses the replacement")
def refused(decision: object, state: Snapshot) -> None:
    """Consent never overrides a stale target."""
    assert decision is Denied.TARGET, "Accepted a replacement cluster"
    _assert_unchanged(state)


@pytest.mark.parametrize("flags", _FLAGS)
def test_delete_consent(flags: tuple[bool, ...]) -> None:
    """Only one combination of all independent authorizations can submit."""
    owned, current, permitted, force, consent = flags
    target = dc.replace(
        _DELETE,
        owner=ENV if owned else None,
        observed=_TARGET if current else None,
        permitted=permitted,
        force=force,
        allow_data_loss=consent,
    )
    result = prepare(target, REQUEST.key)
    assert isinstance(result, Request) == all(flags), "Wrong deletion authority"


def test_replay(tmp_path: Path) -> None:
    """Separate operation scopes and replay each committed job exactly once."""
    directory, _ = registered(tmp_path)
    jobs = set()
    with ledger(directory) as store:
        for action in Action:
            target = dc.replace(_DELETE, action=action)
            if action is Action.CREATE:
                target = dc.replace(target, recorded=None, observed=None, owner=None)
            target = dc.replace(
                target,
                force=action is Action.DELETE,
                allow_data_loss=action is Action.DELETE,
            )
            request = prepare(target, REQUEST.key)
            assert isinstance(request, Request), "Refused approved action"
            assert request.operation == ("environment", action.value), "Wrong scope"
            receipt = submit(store, request, MANAGER, MANAGER)
            assert isinstance(receipt, Receipt), "No receipt"
            assert receipt.created, "Operation collision"
            jobs.add(receipt.job.job)
            before = snapshot(directory)
            replay = submit(store, request, MANAGER, MANAGER)
            assert replay == dc.replace(receipt, created=False), "Unstable replay"
            altered = dc.replace(
                request, plan=dc.replace(request.plan, plan=Digest.of(b"changed"))
            )
            conflict = submit(store, altered, MANAGER, MANAGER)
            assert conflict is Refusal.IDEMPOTENCY_CONFLICT, "Changed plan replayed"
            assert snapshot(directory) == before, "Replay modified history"
    assert len(jobs) == len(Action), "Duplicated operation scope"


@pytest.mark.parametrize("action", [Action.CREATE, Action.UPDATE])
def test_no_delete_flags(action: Action) -> None:
    """Refuse cross-operation authorization and existing creation targets."""
    target = dc.replace(_DELETE, action=action)
    if action is Action.CREATE:
        existing = prepare(target, REQUEST.key)
        assert existing is Denied.TARGET, "Creation reused an existing target"
        target = dc.replace(target, recorded=None, observed=None, owner=None)
    preview = prepare(target, REQUEST.key, dry_run=True)
    expected = Preview(action, REQUEST.plan, loses_volumes=False)
    assert preview == expected, "Non-destructive preview changed"
    forced = prepare(dc.replace(target, force=True), REQUEST.key)
    assert forced is Denied.CONSENT, "Misplaced force accepted"


def test_foreign_owner() -> None:
    """A matching observation cannot override a foreign ledger owner."""
    foreign = dc.replace(_DELETE, owner=Digest.of(b"foreign"))
    result = prepare(foreign, REQUEST.key, dry_run=True)
    assert result is Denied.TARGET, "Preview inferred ownership from identity"
