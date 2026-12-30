"""Refuse cleanup without matching inventory and complete evidence."""

import dataclasses as dc

import pytest
from pytest_bdd import given, scenarios, then, when

from khufu.application.cleanup import Execution, cleanup
from khufu.application.evidence import Channel, Source, collect
from khufu.domain.cleanup import Decision, Policy, Resource, Stage, Status, decide
from khufu.domain.jobs import State
from khufu.domain.ledger import Digest, Inventory
from tests.test_plan_digest import witness

scenarios("features/cleanup.feature")
_ENV = Digest.of(b"owned")
_CLUSTER = Inventory(Digest.of(b"provider-ca-marker"), _ENV)
_OTHER = Inventory(Digest.of(b"provider-ca-replaced"), _ENV)
_CONTROL = Resource(_CLUSTER, Stage.ENVIRONMENT)


@given("a replacement outside the recorded inventory", target_fixture="replacement")
def changed_identity() -> Inventory:
    """Supply a different live marker under the same logical name.

    Returns
    -------
    Inventory
        The replacement identity.
    """
    return _OTHER


@when("forced cleanup is requested", target_fixture="decision")
def forced(replacement: Inventory) -> Decision:
    """Grant every caller option.

    Returns
    -------
    Decision
        The disposition of the replacement.
    """
    policy = Policy(
        environment=_ENV,
        primary=State.SUCCEEDED,
        disposable=True,
        force=True,
        allow_data_loss=True,
    )
    return decide(policy, (_CONTROL,), (replacement,))


@then("the replacement is reported and untouched")
def untouched(decision: Decision) -> None:
    """Do not lose the orphan when refusing to proceed."""
    assert decision.orphans == (_OTHER,), "Missing orphan"
    assert decision.status is Status.REFUSED, "Replacement authorized"
    assert not decision.actions, "Admitted deletion"


@given("a failed disposable run", target_fixture="policy")
def failed_policy() -> Policy:
    """Use the ordinary failure default.

    Returns
    -------
    Policy
        A failed disposable validation.
    """
    return Policy(environment=_ENV, primary=State.FAILED, disposable=True)


@when("default cleanup is requested", target_fixture="decision")
def default_cleanup(policy: Policy) -> Decision:
    """Present matching ownership.

    Returns
    -------
    Decision
        Cleanup admission.
    """
    return decide(policy, (_CONTROL,), (_CLUSTER,))


@then("the environment is retained")
def retained(decision: Decision) -> None:
    """A retained environment needs no effect."""
    assert decision.status is Status.RETAINED, "Expected retention"
    assert not decision.actions, "Retained resources targeted"
